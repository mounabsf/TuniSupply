"""Formats JSON attendus de Gemini et leur VALIDATION côté backend.

Rien de ce que renvoie Gemini n'est transmis à React sans être passé par ces validateurs :
valeurs autorisées, bornes numériques, tailles de texte, références connues.
Les validateurs lèvent ValueError ; `gemini_client.generer_json` la convertit en
GeminiError("REPONSE_INVALIDE").

Niveaux de risque (codes de l'API et de l'interface) : FAIBLE, MOYEN, ELEVE, CRITIQUE.
Source UNIQUE des seuils : BORNES_SCORE (0-29, 30-59, 60-84, 85-100).
"""
import re
import unicodedata

NIVEAUX = ("FAIBLE", "MOYEN", "ELEVE", "CRITIQUE")
LEGITIMITES = ("PLAUSIBLE", "A_VERIFIER", "PEU_PLAUSIBLE")

MAX_RESUME = 700
MAX_PHRASE = 400
MAX_LISTE = 8

# Synonymes tolérés (Gemini peut répondre en anglais ou au féminin)
_SYNONYMES_NIVEAU = {
    "FAIBLE": "FAIBLE", "LOW": "FAIBLE", "BAS": "FAIBLE",
    "MOYEN": "MOYEN", "MOYENNE": "MOYEN", "MEDIUM": "MOYEN", "MODERE": "MOYEN", "MODEREE": "MOYEN",
    "ELEVE": "ELEVE", "ELEVEE": "ELEVE", "HIGH": "ELEVE", "HAUT": "ELEVE",
    "CRITIQUE": "CRITIQUE", "CRITICAL": "CRITIQUE",
}
_LEGITIMITE_PAR_NIVEAU = {"FAIBLE": "PLAUSIBLE", "MOYEN": "A_VERIFIER", "ELEVE": "PEU_PLAUSIBLE",
                           "CRITIQUE": "PEU_PLAUSIBLE"}
# Bornes du score indicatif pour chaque niveau : le score reste cohérent avec le niveau affiché.
BORNES_SCORE = {"FAIBLE": (0, 29), "MOYEN": (30, 59), "ELEVE": (60, 84), "CRITIQUE": (85, 100)}


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFD", str(texte)) if unicodedata.category(c) != "Mn")


def normaliser_niveau(valeur):
    cle = _sans_accents(valeur).strip().upper().replace(" ", "_")
    if cle not in _SYNONYMES_NIVEAU:
        raise ValueError(f"niveau de risque inconnu : {str(valeur)[:30]!r}")
    return _SYNONYMES_NIVEAU[cle]


def niveau_pour_score(score):
    """Niveau correspondant à un score 0-100 (mêmes seuils que les calculs de règles)."""
    if score >= BORNES_SCORE["CRITIQUE"][0]:
        return "CRITIQUE"
    if score >= BORNES_SCORE["ELEVE"][0]:
        return "ELEVE"
    return "MOYEN" if score >= BORNES_SCORE["MOYEN"][0] else "FAIBLE"


def _texte(valeur, maximum, nom):
    if not isinstance(valeur, str):
        raise ValueError(f"{nom} doit être un texte")
    # supprime les caractères de contrôle ; conserve accents et ponctuation
    propre = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", valeur)
    propre = re.sub(r"\s+", " ", propre).strip()
    return propre[:maximum]


def _liste_textes(valeur, nom):
    if valeur is None:
        return []
    if not isinstance(valeur, list):
        raise ValueError(f"{nom} doit être une liste")
    elements = [_texte(v, MAX_PHRASE, nom) for v in valeur if isinstance(v, str)]
    return [e for e in elements if e][:MAX_LISTE]


def _score(valeur):
    if isinstance(valeur, bool):
        raise ValueError("score invalide")
    try:
        nombre = float(valeur)
    except (TypeError, ValueError) as exc:
        raise ValueError("score non numérique") from exc
    if nombre != nombre or nombre in (float("inf"), float("-inf")):
        raise ValueError("score non fini")
    return int(round(min(100.0, max(0.0, nombre))))


def valider_evaluation(item):
    """Évaluation unique : niveau + score + résumé + motifs + recommandations."""
    if not isinstance(item, dict):
        raise ValueError("l'évaluation doit être un objet JSON")
    niveau = normaliser_niveau(item.get("risk_level"))
    resume = _texte(item.get("summary", ""), MAX_RESUME, "summary")
    if not resume:
        raise ValueError("summary vide")
    return {
        "risk_level": niveau,
        "score": _score(item.get("score")),
        "summary": resume,
        "reasons": _liste_textes(item.get("reasons"), "reasons"),
        "recommendations": _liste_textes(item.get("recommendations"), "recommendations"),
    }


def valider_demande(data):
    """Analyse d'UNE demande d'allocation (fonctionnalité A)."""
    resultat = valider_evaluation(data)
    brut = _sans_accents(data.get("legitimacy", "")).strip().upper().replace(" ", "_")
    resultat["legitimacy"] = brut if brut in LEGITIMITES else _LEGITIMITE_PAR_NIVEAU[resultat["risk_level"]]
    return resultat


def fabriquer_validateur_lot(cle_liste, refs_attendues):
    """Validateur d'une réponse portant sur plusieurs éléments (comportements, pénurie).

    Format : {"<cle_liste>": [{"ref": "D1", <évaluation>}, ...],
              "synthese": "...", "recommandations_globales": ["..."]}
    Un élément invalide ou de référence inconnue est ignoré SANS faire échouer le lot ;
    si aucun élément n'est valide, la réponse entière est rejetée.
    """
    refs = set(refs_attendues)

    def validateur(data):
        if not isinstance(data, dict) or not isinstance(data.get(cle_liste), list):
            raise ValueError(f"« {cle_liste} » doit être une liste")
        elements, ignores = {}, 0
        for brut in data[cle_liste]:
            try:
                ref = _texte(brut.get("ref", ""), 40, "ref") if isinstance(brut, dict) else ""
                if ref not in refs or ref in elements:
                    raise ValueError("référence inconnue ou dupliquée")
                evaluation = valider_evaluation(brut)
            except ValueError:
                ignores += 1
                continue
            elements[ref] = evaluation
        if not elements:
            raise ValueError("aucun élément valide dans la réponse")
        return {
            "elements": elements,
            "ignores": ignores,
            "synthese": _texte(data.get("synthese", ""), MAX_RESUME, "synthese"),
            "recommandations_globales": _liste_textes(data.get("recommandations_globales"),
                                                      "recommandations_globales"),
        }

    return validateur


def aligner_score(niveau, score):
    """Ramène le score dans la plage du niveau retenu (cohérence niveau/score affichés)."""
    bas, haut = BORNES_SCORE[niveau]
    return min(haut, max(bas, score))
