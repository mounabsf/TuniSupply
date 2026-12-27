"""Orchestration des analyses IA : données réelles -> calculs Django -> Gemini -> validation.

Garanties de conception
-----------------------
* Les chiffres viennent TOUJOURS de `indicateurs.py` (déterministe) ; Gemini ne fait qu'interpréter.
* Les faits envoyés à Gemini sont anonymisés (`anonymisation.py`).
* Gemini peut RELEVER le niveau de risque mais jamais le descendre sous celui des règles objectives.
* Si Gemini est indisponible (clé absente, quota, réseau, réponse invalide…), chaque fonction
  renvoie quand même le résultat des règles avec `ia_disponible = False` et un code d'erreur lisible :
  l'application ne dépend jamais de l'IA.
* Rien n'accepte ni ne refuse une demande : ce sont des évaluations indicatives.
* Seules les analyses Gemini RÉUSSIES sont enregistrées (historique) ; elles servent aussi de cache
  pendant 24 h tant que les faits n'ont pas changé (économie du quota).
"""
import hashlib
import logging
import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from comptes.models import Role
from demandes.models import DemandeAllocation, Produit, StatutDemande, ZoneGeographique

from . import gemini_client, indicateurs, schemas
from .anonymisation import Pseudonymes, empreinte, faits_cellule, faits_demande
from .gemini_client import GeminiError
from .models import AnalyseIA, TypeAnalyse
from .prompts import comportements as p_comportements
from .prompts import demande as p_demande
from .prompts import penurie as p_penurie

logger = logging.getLogger("ia")

DUREE_CACHE = timedelta(hours=24)
MAX_LOT_COMPORTEMENTS = 10      # demandes envoyées à Gemini en UN appel
MAX_LOT_PENURIE = 12            # couples (gouvernorat, produit) envoyés en UN appel
MAX_DEMANDES_EVALUEES = 500     # garde-fou de performance pour les listes
ORDRE = {"FAIBLE": 0, "MOYEN": 1, "ELEVE": 2, "CRITIQUE": 3}
VERSIONS = {TypeAnalyse.DEMANDE: p_demande.VERSION, TypeAnalyse.COMPORTEMENT: p_comportements.VERSION,
            TypeAnalyse.PENURIE: p_penurie.VERSION}


# ----------------------------------------------------------------------------------------
# Briques communes
# ----------------------------------------------------------------------------------------
def fusionner(niveau_regles, score_regles, ia):
    """(niveau, score, relevé_par_les_règles) : l'IA ne peut pas descendre sous les règles."""
    if ORDRE[niveau_regles] > ORDRE[ia["risk_level"]]:
        return niveau_regles, score_regles, True
    return ia["risk_level"], schemas.aligner_score(ia["risk_level"], ia["score"]), False


def _erreur(exc):
    return {"code": exc.code, "message": exc.message_public}


def cle_lot(empreintes):
    """Identifie un ensemble d'éléments analysés ENSEMBLE : change dès qu'un fait de l'un d'eux change."""
    return hashlib.sha256("|".join(sorted(empreintes)).encode("utf-8")).hexdigest()


def _synthese_en_cache(type_analyse, lot_cle):
    """Synthèse + recommandations globales déjà produites pour CE lot (moins de 24 h), sinon None.

    Elles sont conservées dans le JSON `resultat` des analyses du lot (aucune table supplémentaire).
    """
    ligne = (AnalyseIA.objects.filter(type_analyse=type_analyse, resultat__lot__cle=lot_cle,
                                      cree_le__gte=timezone.now() - DUREE_CACHE).order_by("-cree_le").first())
    if ligne is None:
        return None
    lot = ligne.resultat["lot"]
    return {"synthese": lot.get("synthese", ""), "recommandations_globales": lot.get("recommandations_globales", [])}


def _enregistrer(type_analyse, *, niveau_regles, score_regles, ia, empreinte_faits, utilisateur,
                 demande=None, gouvernorat="", produit="", lot=None):
    niveau, score, releve = fusionner(niveau_regles, score_regles, ia)
    resultat = {"summary": ia["summary"], "reasons": ia["reasons"],
                "recommendations": ia["recommendations"], "releve_par_regles": releve,
                "niveau_ia": ia["risk_level"], "score_ia": ia["score"]}
    if "legitimacy" in ia:
        resultat["legitimacy"] = ia["legitimacy"]
    if lot:   # synthèse du lot, pour pouvoir la restituer quand les analyses sont relues depuis le cache
        resultat["lot"] = lot
    return AnalyseIA.objects.create(
        type_analyse=type_analyse, demande=demande, gouvernorat=gouvernorat, produit=produit[:200],
        niveau_regles=niveau_regles, score_regles=score_regles, niveau=niveau, score=score,
        resultat=resultat, empreinte=empreinte_faits, modele=settings.GEMINI_MODEL[:80],
        cree_par=utilisateur if getattr(utilisateur, "is_authenticated", False) else None)


def _recente(type_analyse, empreinte_faits, **cible):
    """Analyse déjà faite sur les MÊMES faits, il y a moins de 24 h (cache)."""
    return (AnalyseIA.objects.filter(type_analyse=type_analyse, empreinte=empreinte_faits,
                                     cree_le__gte=timezone.now() - DUREE_CACHE, **cible)
            .select_related("cree_par").first())


def serialiser(analyse, *, a_jour=None, role=None):
    """Analyse enregistrée -> dictionnaire pour l'API (aucune donnée personnelle)."""
    if analyse is None:
        return None
    r = analyse.resultat
    return {
        "id": analyse.pk, "type": analyse.type_analyse, "demande_id": analyse.demande_id,
        "gouvernorat": analyse.gouvernorat, "produit": analyse.produit,
        "niveau": analyse.niveau, "score": analyse.score,
        "niveau_regles": analyse.niveau_regles, "score_regles": analyse.score_regles,
        "releve_par_regles": r.get("releve_par_regles", False),
        "resume": r.get("summary", ""), "motifs": r.get("reasons", []),
        "recommandations": r.get("recommendations", []), "legitimite": r.get("legitimacy"),
        "modele": analyse.modele, "cree_le": analyse.cree_le.isoformat(),
        "a_jour": a_jour,   # False : les données ont changé depuis l'analyse
        "cree_par": (analyse.cree_par.get_username() if role == Role.ADMIN and analyse.cree_par else None),
    }


def options_filtres():
    """Valeurs réelles pour les filtres de l'interface (produits et gouvernorats existants)."""
    return {
        "produits": list(Produit.objects.order_by("nom").values("id", "nom")),
        "gouvernorats": sorted(set(ZoneGeographique.objects.values_list("gouvernorat", flat=True))),
    }


def _appel_lot(prompt_module, cle_liste, refs, charge):
    """Un appel Gemini portant sur plusieurs éléments. Renvoie (résultat validé | None, erreur | None)."""
    try:
        return gemini_client.generer_json(
            systeme=prompt_module.SYSTEME, utilisateur=charge,
            validateur=schemas.fabriquer_validateur_lot(cle_liste, refs), max_tokens=8192), None
    except GeminiError as exc:
        return None, _erreur(exc)


def _enumerer(numeros):
    """['5', '8', '11'] -> « n°5, n°8 et n°11 »."""
    etiquettes = [f"n°{n}" for n in numeros]
    return etiquettes[0] if len(etiquettes) == 1 else ", ".join(etiquettes[:-1]) + " et " + etiquettes[-1]


def _rendre_lisible(lot, pseudo, libelle_de):
    """Remplace les références temporaires (D1, C1, R1…) citées par Gemini par des libellés neutres."""
    def traduire(texte):
        texte = pseudo.rendre_lisible(texte, libelle_de)
        # « du commerce C1 » -> « du commerce le commerce de la demande n°5 » -> « du commerce de la demande n°5 »
        # pluriel : « commerces C1 et C3 » -> « commerces des demandes n°5 et n°8 »
        unite = r"(?:le |du )?commerce de la demande n°(\d+)"
        texte = re.sub(rf"(?i)\bcommerces\s+({unite}(?:\s*(?:,|et)\s*{unite})+)",
                       lambda m: "commerces des demandes " + _enumerer(re.findall(r"n°(\d+)", m.group(1))), texte)
        texte = re.sub(r"(?i)\bcommerce\s+(?:le |du )?commerce de la demande", "commerce de la demande", texte)
        return re.sub(r"(?i)\bdemandes?\s+la demande n°", "demande n°", texte)

    lot["synthese"] = traduire(lot["synthese"])
    lot["recommandations_globales"] = [traduire(t) for t in lot["recommandations_globales"]]
    for ia in lot["elements"].values():
        ia["summary"] = traduire(ia["summary"])
        ia["reasons"] = [traduire(t) for t in ia["reasons"]]
        ia["recommendations"] = [traduire(t) for t in ia["recommendations"]]


# ----------------------------------------------------------------------------------------
# A) Analyse d'une demande d'allocation
# ----------------------------------------------------------------------------------------
def charger_demande(pk):
    return (DemandeAllocation.objects.select_related("commerce__zone", "commercant")
            .prefetch_related("lignes__produit").get(pk=pk))


def _vue_demande(demande, ev, *, analyse, role, a_jour=None, erreur=None, depuis_cache=False):
    commerce = demande.commerce
    return {
        "demande": {
            "id": demande.pk, "date_demande": demande.date_demande.isoformat(),
            "statut": demande.statut, "statut_label": demande.get_statut_display(),
            "score_legitime": float(demande.score_legitime),
            "commerce": {"id": commerce.pk, "nom": commerce.nom_boutique,
                         "adresse": commerce.adresse, "gouvernorat": commerce.zone.gouvernorat},
            # identité du commerçant : réservée à l'administrateur
            "commercant": (demande.commercant.get_full_name() or demande.commercant.get_username())
            if role == Role.ADMIN else None,
        },
        "indicateurs": {k: ev[k] for k in ("lignes", "historique", "signaux", "score_regles",
                                          "niveau_regles", "donnees_manquantes")},
        "analyse": serialiser(analyse, a_jour=a_jour, role=role),
        "ia_disponible": erreur is None, "erreur": erreur, "depuis_cache": depuis_cache,
        "ia": gemini_client.configuration_publique(),
    }


def consulter_demande(demande, role):
    """Indicateurs + dernière analyse enregistrée. N'appelle JAMAIS Gemini."""
    ev = indicateurs.evaluer_demandes([demande])[demande.pk]
    faits = faits_demande(ev)
    analyse = (demande.analyses_ia.filter(type_analyse__in=[TypeAnalyse.DEMANDE, TypeAnalyse.COMPORTEMENT])
               .select_related("cree_par").first())
    a_jour = None if analyse is None else analyse.empreinte == empreinte(VERSIONS[analyse.type_analyse], faits)
    return _vue_demande(demande, ev, analyse=analyse, role=role, a_jour=a_jour)


def analyser_demande(demande, utilisateur, role, forcer=False):
    """Lance l'analyse Gemini d'une demande (ou réutilise une analyse récente identique)."""
    ev = indicateurs.evaluer_demandes([demande])[demande.pk]
    faits = faits_demande(ev)
    emp = empreinte(p_demande.VERSION, faits)

    if not forcer:
        existante = _recente(TypeAnalyse.DEMANDE, emp, demande=demande)
        if existante:
            return _vue_demande(demande, ev, analyse=existante, role=role, a_jour=True, depuis_cache=True)

    try:
        ia = gemini_client.generer_json(systeme=p_demande.SYSTEME, utilisateur=p_demande.construire(faits),
                                        validateur=schemas.valider_demande)
    except GeminiError as exc:
        derniere = consulter_demande(demande, role)
        derniere.update({"ia_disponible": False, "erreur": _erreur(exc)})
        return derniere

    analyse = _enregistrer(
        TypeAnalyse.DEMANDE, niveau_regles=ev["niveau_regles"], score_regles=ev["score_regles"], ia=ia,
        empreinte_faits=emp, utilisateur=utilisateur, demande=demande, gouvernorat=ev["gouvernorat"],
        produit=", ".join(dict.fromkeys(l["produit"] for l in ev["lignes"])))
    return _vue_demande(demande, ev, analyse=analyse, role=role, a_jour=True)


# ----------------------------------------------------------------------------------------
# B) Comportements potentiellement spéculatifs (liste de demandes)
# ----------------------------------------------------------------------------------------
def _demandes_filtrees(statut, produit_id, gouvernorat):
    qs = (DemandeAllocation.objects.select_related("commerce__zone", "commercant")
          .prefetch_related("lignes__produit").order_by("-date_demande"))
    if statut and statut != "TOUS":
        qs = qs.filter(statut=statut)
    if produit_id:
        qs = qs.filter(lignes__produit_id=produit_id).distinct()
    if gouvernorat:
        qs = qs.filter(commerce__zone__gouvernorat=gouvernorat)
    return list(qs[:MAX_DEMANDES_EVALUEES])


def _candidats(statut, produit_id, gouvernorat, niveau, ids=None):
    """[(demande, évaluation)] triés par score décroissant. Par défaut : niveau MOYEN ou plus."""
    if ids:
        demandes = list(DemandeAllocation.objects.select_related("commerce__zone", "commercant")
                        .prefetch_related("lignes__produit").filter(pk__in=ids))
    else:
        demandes = _demandes_filtrees(statut, produit_id, gouvernorat)
    evaluations = indicateurs.evaluer_demandes(demandes)
    retenus = []
    for demande in demandes:
        ev = evaluations[demande.pk]
        if not ids:
            if niveau and ev["niveau_regles"] != niveau:
                continue
            if not niveau and ev["niveau_regles"] == "FAIBLE":
                continue
        retenus.append((demande, ev))
    # score décroissant ; à score égal, la demande la plus récente d'abord
    retenus.sort(key=lambda t: (-t[1]["score_regles"], -t[0].date_demande.timestamp()))
    return retenus


def _ligne_comportement(demande, ev, analyse, a_jour, role, origine=None):
    commerce = demande.commerce
    return {
        "demande_id": demande.pk, "date_demande": demande.date_demande.isoformat(),
        "statut": demande.statut, "statut_label": demande.get_statut_display(),
        "commerce": {"nom": commerce.nom_boutique, "gouvernorat": commerce.zone.gouvernorat,
                     # adresse et identité du commerçant : administrateur uniquement
                     "adresse": commerce.adresse if role == Role.ADMIN else None},
        "commercant": ((demande.commercant.get_full_name() or demande.commercant.get_username())
                       if role == Role.ADMIN else None),
        "produits": [{"produit": l["produit"], "quantite": l["quantite_demandee"], "plafond": l["plafond"],
                      "ratio_plafond": l["ratio_plafond"], "quantite_depassee": l["quantite_depassee"],
                      "stock_commerce": l["stock_commerce"]} for l in ev["lignes"]],
        "score_regles": ev["score_regles"], "niveau_regles": ev["niveau_regles"],
        "signaux": ev["signaux"], "donnees_manquantes": ev["donnees_manquantes"],
        "analyse": serialiser(analyse, a_jour=a_jour, role=role),
        # d'où vient le résultat affiché : GEMINI (appel à l'instant), CACHE (analyse Gemini
        # déjà enregistrée, aucun appel), PERIMEE (analyse enregistrée mais données modifiées depuis)
        # ou REGLES (aucune analyse Gemini pour cette demande)
        "origine": origine or ("PERIMEE" if analyse and a_jour is False else "CACHE" if analyse else "REGLES"),
    }


def _dernieres_analyses(demandes_ids):
    """{demande_id: dernière analyse (demande ou comportement)}."""
    trouvees = {}
    for a in (AnalyseIA.objects.filter(demande_id__in=demandes_ids,
                                       type_analyse__in=[TypeAnalyse.DEMANDE, TypeAnalyse.COMPORTEMENT])
              .select_related("cree_par").order_by("-cree_le", "-pk")):
        trouvees.setdefault(a.demande_id, a)
    return trouvees


def _lignes_avec_analyses(retenus, role):
    analyses = _dernieres_analyses([d.pk for d, _ in retenus])
    lignes = []
    for demande, ev in retenus:
        analyse = analyses.get(demande.pk)
        a_jour = None if analyse is None else analyse.empreinte == empreinte(
            VERSIONS[analyse.type_analyse], faits_demande(ev))
        lignes.append(_ligne_comportement(demande, ev, analyse, a_jour, role))
    return lignes


def lister_comportements(role, statut="EN_ATTENTE", produit_id=None, gouvernorat=None, niveau=None,
                         limite=50):
    """Demandes potentiellement anormales (règles chiffrées). N'appelle JAMAIS Gemini."""
    retenus = _candidats(statut, produit_id, gouvernorat, niveau)
    return {
        "total": len(retenus),
        "lignes": _lignes_avec_analyses(retenus[:limite], role),
        "filtres": options_filtres(),
        "ia": gemini_client.configuration_publique(),
        "limite_lot": MAX_LOT_COMPORTEMENTS,
    }


def analyser_comportements(utilisateur, role, statut="EN_ATTENTE", produit_id=None, gouvernorat=None,
                           niveau=None, ids=None, forcer=False):
    """Analyse Gemini GROUPÉE (un seul appel) des demandes les plus suspectes selon les règles."""
    retenus = _candidats(statut, produit_id, gouvernorat, niveau, ids=ids)[:MAX_LOT_COMPORTEMENTS]
    reponse = {"ia_disponible": True, "erreur": None, "synthese": "", "recommandations_globales": [],
               "nb_demandes": len(retenus), "nb_analysees": 0, "nb_depuis_cache": 0, "nb_nouvelles": 0,
               "appel_gemini": False, "partiel": False, "synthese_fournie": False,
               "lignes": [], "ia": gemini_client.configuration_publique()}
    if not retenus:
        reponse["message"] = "Aucune demande potentiellement anormale à analyser avec ces filtres."
        return reponse

    faits = {d.pk: faits_demande(ev) for d, ev in retenus}
    emp = {pk: empreinte(p_comportements.VERSION, f) for pk, f in faits.items()}
    lot_cle = cle_lot(emp.values())
    analyses = {}
    if not forcer:
        for demande, _ in retenus:
            cache = _recente(TypeAnalyse.COMPORTEMENT, emp[demande.pk], demande=demande)
            if cache:
                analyses[demande.pk] = cache
        deja = _synthese_en_cache(TypeAnalyse.COMPORTEMENT, lot_cle)
        if len(analyses) == len(retenus) and deja is not None:
            reponse.update(deja)
            reponse["synthese_fournie"] = bool(deja["synthese"] or deja["recommandations_globales"])
        else:
            # lot incomplet ou jamais synthétisé tel quel : on réanalyse tout le lot en UN appel,
            # sinon la synthèse ne porterait que sur une partie des demandes affichées
            analyses = {}
    reponse["nb_depuis_cache"] = len(analyses)

    a_envoyer = [(d, ev) for d, ev in retenus if d.pk not in analyses]
    origines = {pk: "CACHE" for pk in analyses}
    if a_envoyer:
        reponse["appel_gemini"] = True
        pseudo = Pseudonymes()
        charge = []
        for demande, _ in a_envoyer:
            charge.append({"ref": pseudo.ref("D", demande.pk),
                           "commerce_ref": pseudo.ref("C", demande.commerce_id), **faits[demande.pk]})
        lot, erreur = _appel_lot(p_comportements, "analyses", pseudo.refs("D"), p_comportements.construire(charge))
        if erreur:
            reponse.update({"ia_disponible": False, "erreur": erreur})
        else:
            # un commerce est désigné par l'une de ses demandes (aucune identité n'est restituée)
            premiere_demande = {}
            for demande, _ in a_envoyer:
                premiere_demande.setdefault(demande.commerce_id, demande.pk)

            def libelle(ref, reel):
                if ref.startswith("D"):
                    return f"la demande n°{reel}"
                if ref.startswith("C"):
                    return f"le commerce de la demande n°{premiere_demande.get(reel, '?')}"
                return None

            _rendre_lisible(lot, pseudo, libelle)
            # la synthèse n'est jamais fabriquée : vide si Gemini n'en a pas fourni
            reponse["synthese"] = lot["synthese"]
            reponse["recommandations_globales"] = lot["recommandations_globales"]
            reponse["synthese_fournie"] = bool(lot["synthese"] or lot["recommandations_globales"])
            resume_lot = {"cle": lot_cle, "synthese": lot["synthese"],
                          "recommandations_globales": lot["recommandations_globales"]}
            for demande, ev in a_envoyer:
                ia = lot["elements"].get(pseudo.ref("D", demande.pk))
                if ia:
                    origines[demande.pk] = "GEMINI"
                    analyses[demande.pk] = _enregistrer(
                        TypeAnalyse.COMPORTEMENT, niveau_regles=ev["niveau_regles"],
                        score_regles=ev["score_regles"], ia=ia, empreinte_faits=emp[demande.pk],
                        utilisateur=utilisateur, demande=demande, gouvernorat=ev["gouvernorat"],
                        produit=", ".join(dict.fromkeys(l["produit"] for l in ev["lignes"])), lot=resume_lot)

    reponse["nb_analysees"] = len(analyses)
    reponse["nb_nouvelles"] = sum(1 for o in origines.values() if o == "GEMINI")
    # Gemini a répondu mais n'a pas traité toutes les demandes envoyées
    reponse["partiel"] = reponse["ia_disponible"] and reponse["nb_analysees"] < reponse["nb_demandes"]
    for demande, ev in retenus:
        analyse = analyses.get(demande.pk)
        reponse["lignes"].append(_ligne_comportement(demande, ev, analyse, True if analyse else None, role,
                                                     origine=origines.get(demande.pk, "REGLES")))
    return reponse


# ----------------------------------------------------------------------------------------
# C) Risque de pénurie par région
# ----------------------------------------------------------------------------------------
def _derniere_penurie():
    """{(gouvernorat, produit): dernière analyse de pénurie}."""
    trouvees = {}
    for a in (AnalyseIA.objects.filter(type_analyse=TypeAnalyse.PENURIE)
              .select_related("cree_par").order_by("-cree_le", "-pk")):
        trouvees.setdefault((a.gouvernorat, a.produit), a)
    return trouvees


def _filtrer_niveau(cellules, niveau):
    return [c for c in cellules if (c["niveau_regles"] == niveau if niveau else True)]


def evaluer_penurie(role, gouvernorat=None, produit_id=None, niveau=None):
    """Risque de pénurie (règles chiffrées) + dernière analyse IA par couple. Sans appel Gemini."""
    resultat = indicateurs.evaluer_penurie(gouvernorat=gouvernorat, produit_id=produit_id)
    precedentes = _derniere_penurie()
    cellules = []
    for cellule in _filtrer_niveau(resultat["cellules"], niveau):
        analyse = precedentes.get((cellule["gouvernorat"], cellule["produit"]))
        a_jour = None if analyse is None else analyse.empreinte == empreinte(
            p_penurie.VERSION, faits_cellule(cellule))
        cellules.append({**cellule, "analyse": serialiser(analyse, a_jour=a_jour, role=role)})
    return {
        "cellules": cellules, "gouvernorats": resultat["gouvernorats"], "limites": resultat["limites"],
        "nb_a_risque": sum(1 for c in resultat["cellules"] if c["niveau_regles"] != "FAIBLE"),
        "filtres": options_filtres(), "ia": gemini_client.configuration_publique(),
        "limite_lot": MAX_LOT_PENURIE,
    }


def analyser_penurie(utilisateur, role, gouvernorat=None, produit_id=None, forcer=False):
    """Interprétation Gemini (un seul appel) des couples les plus à risque selon les règles."""
    resultat = indicateurs.evaluer_penurie(gouvernorat=gouvernorat, produit_id=produit_id)
    retenues = [c for c in resultat["cellules"] if c["niveau_regles"] != "FAIBLE"][:MAX_LOT_PENURIE]
    reponse = {"ia_disponible": True, "erreur": None, "synthese": "", "recommandations_globales": [],
               "nb_regions": len(retenues), "nb_analysees": 0, "nb_depuis_cache": 0, "nb_nouvelles": 0,
               "appel_gemini": False, "partiel": False, "synthese_fournie": False,
               "ia": gemini_client.configuration_publique()}
    if not retenues:
        reponse["message"] = "Aucun risque de pénurie à interpréter avec ces filtres."
        reponse.update({"cellules": []})
        return reponse

    cle = lambda c: (c["gouvernorat"], c["produit"])  # noqa: E731
    faits = {cle(c): faits_cellule(c) for c in retenues}
    emp = {k: empreinte(p_penurie.VERSION, f) for k, f in faits.items()}
    lot_cle = cle_lot(emp.values())
    analyses = {}
    if not forcer:
        for c in retenues:
            cache = _recente(TypeAnalyse.PENURIE, emp[cle(c)], gouvernorat=c["gouvernorat"], produit=c["produit"])
            if cache:
                analyses[cle(c)] = cache
        deja = _synthese_en_cache(TypeAnalyse.PENURIE, lot_cle)
        if len(analyses) == len(retenues) and deja is not None:
            reponse.update(deja)
            reponse["synthese_fournie"] = bool(deja["synthese"] or deja["recommandations_globales"])
        else:
            analyses = {}
    reponse["nb_depuis_cache"] = len(analyses)

    a_envoyer = [c for c in retenues if cle(c) not in analyses]
    origines = {k: "CACHE" for k in analyses}
    if a_envoyer:
        reponse["appel_gemini"] = True
        pseudo = Pseudonymes()
        charge = [{"ref": pseudo.ref("R", cle(c)), **faits[cle(c)]} for c in a_envoyer]
        lot, erreur = _appel_lot(p_penurie, "analyses", pseudo.refs("R"),
                                 p_penurie.construire(charge, resultat["limites"]))
        if erreur:
            reponse.update({"ia_disponible": False, "erreur": erreur})
        else:
            _rendre_lisible(lot, pseudo, lambda ref, reel: f"{reel[1]} ({reel[0]})" if ref.startswith("R") else None)
            reponse["synthese"] = lot["synthese"]
            reponse["recommandations_globales"] = lot["recommandations_globales"]
            reponse["synthese_fournie"] = bool(lot["synthese"] or lot["recommandations_globales"])
            resume_lot = {"cle": lot_cle, "synthese": lot["synthese"],
                          "recommandations_globales": lot["recommandations_globales"]}
            for c in a_envoyer:
                ia = lot["elements"].get(pseudo.ref("R", cle(c)))
                if ia:
                    origines[cle(c)] = "GEMINI"
                    analyses[cle(c)] = _enregistrer(
                        TypeAnalyse.PENURIE, niveau_regles=c["niveau_regles"], score_regles=c["score_regles"],
                        ia=ia, empreinte_faits=emp[cle(c)], utilisateur=utilisateur,
                        gouvernorat=c["gouvernorat"], produit=c["produit"], lot=resume_lot)

    reponse["nb_analysees"] = len(analyses)
    reponse["nb_nouvelles"] = sum(1 for o in origines.values() if o == "GEMINI")
    reponse["partiel"] = reponse["ia_disponible"] and reponse["nb_analysees"] < reponse["nb_regions"]
    reponse["cellules"] = [{**c, "origine": origines.get(cle(c), "REGLES"),
                            "analyse": serialiser(analyses.get(cle(c)), a_jour=True if cle(c) in analyses else None,
                                                  role=role)} for c in retenues]
    return reponse


# ----------------------------------------------------------------------------------------
# D) Centre d'analyse : synthèse et historique
# ----------------------------------------------------------------------------------------
TYPES_PAR_ROLE = {
    Role.ADMIN: [t.value for t in TypeAnalyse],
    Role.INSPECTEUR: [t.value for t in TypeAnalyse],
    Role.GROSSISTE: [TypeAnalyse.DEMANDE.value, TypeAnalyse.PENURIE.value],
    Role.LOGISTICIEN: [TypeAnalyse.PENURIE.value],
}


def _historique_qs(role, type_analyse=None, produit_id=None, gouvernorat=None, niveau=None):
    autorises = TYPES_PAR_ROLE.get(role, [])
    qs = AnalyseIA.objects.filter(type_analyse__in=autorises).select_related("cree_par")
    if type_analyse:
        qs = qs.filter(type_analyse=type_analyse)
    if produit_id:
        nom = Produit.objects.filter(pk=produit_id).values_list("nom", flat=True).first()
        qs = qs.filter(produit__icontains=nom) if nom else qs.none()
    if gouvernorat:
        qs = qs.filter(gouvernorat=gouvernorat)
    if niveau:
        qs = qs.filter(niveau=niveau)
    return qs


def historique(role, type_analyse=None, produit_id=None, gouvernorat=None, niveau=None, limite=50):
    qs = _historique_qs(role, type_analyse, produit_id, gouvernorat, niveau)
    return {"total": qs.count(),
            "analyses": [serialiser(a, role=role) for a in qs[:limite]],
            "filtres": options_filtres()}


def synthese(role, produit_id=None, gouvernorat=None):
    """Indicateurs du Centre d'analyse IA, calculés sur les données réelles."""
    demandes = _demandes_filtrees(StatutDemande.EN_ATTENTE, produit_id, gouvernorat)
    evaluations = indicateurs.evaluer_demandes(demandes)
    repartition = {"FAIBLE": 0, "MOYEN": 0, "ELEVE": 0, "CRITIQUE": 0}
    for ev in evaluations.values():
        repartition[ev["niveau_regles"]] += 1

    analyses = _historique_qs(role, None, produit_id, gouvernorat, None)
    autorises = TYPES_PAR_ROLE.get(role, [])
    derniere = analyses.first()
    penurie = indicateurs.evaluer_penurie(gouvernorat=gouvernorat, produit_id=produit_id)
    return {
        "demandes_en_attente": len(demandes),
        "demandes_a_risque": repartition["MOYEN"] + repartition["ELEVE"] + repartition["CRITIQUE"],
        "repartition_regles": repartition,
        "demandes_analysees_ia": analyses.filter(demande_id__in=list(evaluations)).values("demande_id")
        .distinct().count(),
        "analyses_total": analyses.count(),
        "analyses_par_type": {t: analyses.filter(type_analyse=t).count() for t in autorises},
        "repartition_analyses_ia": {n: analyses.filter(niveau=n).count() for n in ("FAIBLE", "MOYEN", "ELEVE", "CRITIQUE")},
        "derniere_analyse": derniere.cree_le.isoformat() if derniere else None,
        "regions_a_risque": sum(1 for g in penurie["gouvernorats"] if g["niveau_regles"] in ("MOYEN", "ELEVE", "CRITIQUE")),
        "couples_a_risque": sum(1 for c in penurie["cellules"] if c["niveau_regles"] != "FAIBLE"),
        "filtres": options_filtres(),
        "ia": gemini_client.configuration_publique(),
    }
