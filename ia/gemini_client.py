"""Client Google Gemini CENTRALISÉ : le seul fichier de TuniSupply qui parle à Gemini.

Toutes les fonctionnalités IA (analyse d'une demande, comportements spéculatifs, risque de
pénurie…) passent par `generer_json`. Aucune vue Django ne doit appeler Gemini directement.

Principes
---------
* Transport : API REST de Gemini avec `urllib` (bibliothèque standard, aucune dépendance).
* Clé API : lue dans `settings.GEMINI_API_KEY`, elle-même lue dans le fichier `.env`.
  Elle est envoyée dans l'en-tête `x-goog-api-key` (jamais dans l'URL, donc jamais dans
  un journal d'accès) et n'apparaît dans aucun message d'erreur, journal ou réponse d'API.
* Toute défaillance (clé absente ou refusée, quota, réseau, délai dépassé, réponse bloquée,
  tronquée ou invalide) devient une `GeminiError` avec un CODE stable et un message en
  français sans donnée sensible. L'appelant décide quoi faire : l'application n'en dépend pas.
* Une réponse de Gemini n'est jamais une vérité : elle est validée par le `validateur` fourni
  par l'appelant avant d'être renvoyée.

Pour les tests, le seul point d'accès réseau est `_requete_http` (à remplacer par un faux).
"""
import json
import logging
import re
import socket
import time
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger("ia.gemini")

URL_BASE = "https://generativelanguage.googleapis.com/v1beta"
MAX_NOUVELLES_TENTATIVES = 2
PAUSE_INITIALE = 1.0  # secondes ; doublée à chaque nouvelle tentative
TAILLE_MAX_REPONSE = 2_000_000  # octets : une réponse plus grosse est anormale

# code -> (message affiché à l'utilisateur, erreur temporaire donc ré-essayable ?)
ERREURS = {
    "CLE_ABSENTE": (
        "La clé API Gemini n'est pas configurée. Renseignez GEMINI_API_KEY dans le fichier "
        ".env à la racine du projet, puis redémarrez le serveur.", False),
    "CLE_INVALIDE": (
        "La clé API Gemini a été refusée (invalide, révoquée ou sans droit sur ce modèle). "
        "Vérifiez GEMINI_API_KEY dans le fichier .env.", False),
    "QUOTA": ("Le quota de l'API Gemini est dépassé. Réessayez plus tard.", False),
    "TIMEOUT": ("Gemini n'a pas répondu dans le délai imparti.", True),
    "RESEAU": ("Impossible de joindre Gemini (problème de réseau).", True),
    "SERVICE": ("Le service Gemini est temporairement indisponible.", True),
    "MODELE": ("Le modèle Gemini configuré est introuvable. Vérifiez GEMINI_MODEL dans le fichier .env.", False),
    "REQUETE": ("Gemini a refusé la requête (format non accepté).", False),
    "REPONSE_BLOQUEE": ("Gemini a bloqué la réponse (filtres de sécurité).", False),
    "REPONSE_VIDE": ("Gemini a renvoyé une réponse vide.", False),
    "REPONSE_TRONQUEE": ("La réponse de Gemini est incomplète (trop longue).", False),
    "REPONSE_INVALIDE": ("La réponse de Gemini n'est pas au format attendu.", False),
    "ERREUR_INCONNUE": ("Erreur inattendue lors de l'appel à Gemini.", False),
}


class GeminiError(Exception):
    """Échec d'un appel à Gemini. `code` est stable ; `message_public` est affichable tel quel."""

    def __init__(self, code, detail=""):
        self.code = code if code in ERREURS else "ERREUR_INCONNUE"
        self.message_public, self.transitoire = ERREURS[self.code]
        # `detail` ne sert qu'au diagnostic (journaux) : jamais envoyé au navigateur.
        self.detail = str(detail)[:300]
        super().__init__(f"{self.code}: {self.message_public}")


# ----------------------------------------------------------------------------------------
# Configuration (lue à chaque appel : un changement de .env + redémarrage suffit)
# ----------------------------------------------------------------------------------------
def est_configure():
    return bool(getattr(settings, "GEMINI_API_KEY", ""))


def configuration_publique():
    """État de la configuration, SANS la clé : sûr à renvoyer au navigateur."""
    return {
        "configuree": est_configure(),
        "modele": getattr(settings, "GEMINI_MODEL", ""),
        "delai_secondes": getattr(settings, "GEMINI_TIMEOUT_SECONDS", 30),
    }


def _cle():
    cle = getattr(settings, "GEMINI_API_KEY", "")
    if not cle:
        raise GeminiError("CLE_ABSENTE")
    return cle


def _modele():
    modele = (getattr(settings, "GEMINI_MODEL", "") or "").strip()
    modele = modele.removeprefix("models/")
    # le nom est inséré dans l'URL : on refuse tout ce qui n'est pas un nom de modèle simple
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,80}", modele):
        raise GeminiError("MODELE", "GEMINI_MODEL contient des caractères non autorisés")
    return modele


# ----------------------------------------------------------------------------------------
# Transport (seul endroit qui touche le réseau)
# ----------------------------------------------------------------------------------------
def _decoder(octets):
    try:
        data = json.loads(octets.decode("utf-8")) if octets else {}
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _requete_http(methode, url, payload, cle, timeout):
    """Envoie la requête et renvoie (code HTTP, corps JSON décodé). Peut lever URLError/OSError."""
    donnees = json.dumps(payload).encode("utf-8") if payload is not None else None
    requete = urllib.request.Request(
        url, data=donnees, method=methode,
        headers={"Content-Type": "application/json", "x-goog-api-key": cle},
    )
    try:
        with urllib.request.urlopen(requete, timeout=timeout) as reponse:
            return reponse.status, _decoder(reponse.read(TAILLE_MAX_REPONSE))
    except urllib.error.HTTPError as erreur:
        try:
            corps = erreur.read(TAILLE_MAX_REPONSE)
        except OSError:
            corps = b""
        return erreur.code, _decoder(corps)


def _pause(secondes):
    time.sleep(secondes)


def _technique(texte):
    """Message d'erreur de Google pour les journaux : tronqué, sans rien qui ressemble à une clé."""
    texte = str(texte)
    cle = getattr(settings, "GEMINI_API_KEY", "")
    if cle:
        texte = texte.replace(cle, "[clé masquée]")      # la clé configurée, où qu'elle apparaisse
    texte = re.sub(r"AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}", "[clé masquée]", texte)
    return " ".join(texte.split())[:200]


def _erreur_http(statut_http, corps):
    """Traduit une réponse HTTP d'erreur de Gemini en GeminiError."""
    info = corps.get("error") if isinstance(corps.get("error"), dict) else {}
    statut_api = str(info.get("status", ""))
    message = str(info.get("message", "")).lower()
    technique = f"http={statut_http} api={statut_api} message={_technique(info.get('message', ''))}"
    if statut_http in (401, 403) or (statut_http == 400 and "api key" in message):
        return GeminiError("CLE_INVALIDE", technique)
    if statut_http == 429:
        return GeminiError("QUOTA", technique)
    if statut_http == 404:
        return GeminiError("MODELE", technique)
    if statut_http == 400:
        return GeminiError("REQUETE", technique)
    if statut_http >= 500:
        return GeminiError("SERVICE", technique)
    return GeminiError("ERREUR_INCONNUE", technique)


def _appeler(methode, chemin, payload=None):
    """Appel HTTP avec nouvelles tentatives sur les erreurs temporaires. Renvoie le corps JSON."""
    cle = _cle()
    url = f"{URL_BASE}/{chemin}"
    timeout = float(getattr(settings, "GEMINI_TIMEOUT_SECONDS", 30))
    # au plus deux nouvelles tentatives, quelle que soit la configuration
    essais = 1 + min(MAX_NOUVELLES_TENTATIVES, max(0, int(getattr(settings, "GEMINI_MAX_RETRIES", 2))))
    debut = time.monotonic()

    for essai in range(essais):
        try:
            statut_http, corps = _requete_http(methode, url, payload, cle, timeout)
        except (TimeoutError, socket.timeout):
            erreur = GeminiError("TIMEOUT")
        except urllib.error.URLError as exc:
            delai = isinstance(exc.reason, (TimeoutError, socket.timeout))
            erreur = GeminiError("TIMEOUT" if delai else "RESEAU", type(exc.reason).__name__)
        except OSError as exc:
            erreur = GeminiError("RESEAU", type(exc).__name__)
        else:
            if statut_http == 200:
                return corps
            erreur = _erreur_http(statut_http, corps)

        # Aucune trace de la clé ni du contenu : uniquement le code et le diagnostic.
        logger.warning("Appel Gemini en échec (essai %s/%s) : %s [%s]",
                       essai + 1, essais, erreur.code, erreur.detail)
        pause = PAUSE_INITIALE * 2 ** essai          # 1 s puis 2 s : délai progressif
        # pas de nouvelle tentative pour une erreur permanente (400, 401/403, 404, 429) ni si le
        # temps déjà passé (+ la pause) dépasserait deux fois le délai maximal configuré
        if erreur.transitoire and essai < essais - 1 and time.monotonic() - debut + pause < 2 * timeout:
            _pause(pause)
            continue
        raise erreur
    raise GeminiError("ERREUR_INCONNUE")  # inatteignable, garde-fou


# ----------------------------------------------------------------------------------------
# Lecture de la réponse
# ----------------------------------------------------------------------------------------
FIN_BLOQUEE = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY"}


def _extraire_texte(corps):
    if (corps.get("promptFeedback") or {}).get("blockReason"):
        raise GeminiError("REPONSE_BLOQUEE", "promptFeedback.blockReason")
    candidats = corps.get("candidates") or []
    if not candidats or not isinstance(candidats[0], dict):
        raise GeminiError("REPONSE_VIDE", "aucun candidat")
    candidat = candidats[0]
    fin = candidat.get("finishReason")
    if fin in FIN_BLOQUEE:
        raise GeminiError("REPONSE_BLOQUEE", f"finishReason={fin}")
    if fin == "MAX_TOKENS":
        raise GeminiError("REPONSE_TRONQUEE", "finishReason=MAX_TOKENS")
    parties = (candidat.get("content") or {}).get("parts") or []
    texte = "".join(p.get("text", "") for p in parties
                    if isinstance(p, dict) and not p.get("thought"))
    if not texte.strip():
        raise GeminiError("REPONSE_VIDE", "texte vide")
    return texte


def _nettoyer_json(texte):
    """Retire une éventuelle clôture ```json … ``` autour de la réponse."""
    texte = texte.strip()
    correspondance = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", texte, re.S | re.I)
    return correspondance.group(1) if correspondance else texte


# ----------------------------------------------------------------------------------------
# API publique du service
# ----------------------------------------------------------------------------------------
def generer_json(*, systeme, utilisateur, validateur, temperature=0.2, max_tokens=4096):
    """Envoie un prompt à Gemini et renvoie la réponse JSON VALIDÉE.

    systeme      : consignes permanentes (rôle, règles, format JSON attendu).
    utilisateur  : les faits à analyser (déjà anonymisés par l'appelant).
    validateur   : fonction(dict) -> dict ; lève ValueError si la réponse est inacceptable.
    Lève GeminiError (code stable) en cas d'échec : l'appelant doit prévoir un mode dégradé.
    """
    payload = {
        "systemInstruction": {"parts": [{"text": systeme}]},
        "contents": [{"role": "user", "parts": [{"text": utilisateur}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }
    corps = _appeler("POST", f"models/{_modele()}:generateContent", payload)
    texte = _extraire_texte(corps)
    try:
        brut = json.loads(_nettoyer_json(texte))
    except ValueError as exc:
        raise GeminiError("REPONSE_INVALIDE", f"JSON illisible : {exc}") from exc
    try:
        return validateur(brut)
    except ValueError as exc:
        raise GeminiError("REPONSE_INVALIDE", str(exc)) from exc


def tester_connexion():
    """Vérifie clé, modèle et réseau avec une requête minuscule (aucune donnée du projet)."""
    debut = time.monotonic()

    def validateur(data):
        if not isinstance(data, dict) or str(data.get("statut", "")).lower() != "ok":
            raise ValueError("réponse de test inattendue")
        return data

    generer_json(
        systeme="Tu es un test de connexion. Réponds uniquement par un objet JSON.",
        utilisateur='Réponds exactement : {"statut": "ok"}',
        validateur=validateur, temperature=0, max_tokens=256,
    )
    return {"ok": True, "modele": _modele(), "duree_ms": int((time.monotonic() - debut) * 1000)}


def lister_modeles():
    """Noms des modèles utilisables avec la clé configurée (pour choisir GEMINI_MODEL)."""
    corps = _appeler("GET", "models?pageSize=100")
    noms = []
    for modele in corps.get("models") or []:
        if "generateContent" in (modele.get("supportedGenerationMethods") or []):
            noms.append(str(modele.get("name", "")).removeprefix("models/"))
    return sorted(n for n in noms if n)
