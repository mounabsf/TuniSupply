"""Calculs DÉTERMINISTES des analyses IA : tout ce qui est chiffre est calculé ICI, par Django.

Gemini n'invente rien : il reçoit les résultats de ce module et se contente de les expliquer.
Chaque règle est explicite, chiffrée et vérifiable ; les seuils sont regroupés ci-dessous.
Si une donnée manque (plafond, stock, historique…), elle est listée dans `donnees_manquantes`
au lieu d'être supposée.

Deux familles de calculs :
  * `evaluer_demandes`  -> signaux de comportement potentiellement anormal pour des demandes
  * `evaluer_penurie`   -> risque de pénurie par couple (gouvernorat, produit)

Un score élevé signale un comportement À VÉRIFIER, jamais une fraude avérée.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from statistics import median

from django.db.models import Q, Sum
from django.utils import timezone

from anomalies.models import SignalementAnomalie, TypeAnomalie
from demandes.models import Commerce, DemandeAllocation, LigneDemande, StatutDemande
from ressources.models import RessourceSubventionnee
from stocks.models import Stock

from .schemas import niveau_pour_score

# ======================================================================
# PARAMÈTRES (tout ajustement se fait ici ; le reste s'adapte)
# ======================================================================
JOURS_FREQUENCE = 14       # fenêtre pour compter les demandes rapprochées d'un même commerce
JOURS_CUMUL = 30           # fenêtre pour cumuler les quantités d'un même produit
JOURS_PAIRS = 90           # fenêtre pour comparer aux autres commerces du gouvernorat
JOURS_ANOMALIES = 90       # fenêtre pour les signalements d'anomalies liés au commerce
MIN_PAIRS = 3              # comparaison aux pairs seulement avec au moins 3 demandes comparables

# points : liste de (seuil minimum, points) du plus grave au moins grave
PTS_DEPASSEMENT = [(Decimal("2"), 50), (Decimal("1.5"), 35)]   # ratio quantité/plafond ; >1 -> PTS_DEPASSEMENT_LEGER
PTS_DEPASSEMENT_LEGER = 20
PTS_CUMUL = [(Decimal("3"), 25), (Decimal("2"), 15)]           # cumul 30 j / plafond
PTS_FREQUENCE = [(5, 25), (3, 15)]                             # nombre de demandes sur 14 jours
PTS_PAIRS = [(Decimal("5"), 25), (Decimal("3"), 15)]           # quantité / médiane des pairs
PTS_STOCK_COMMERCE_ELEVE = 15                                  # stock déjà >= un plafond complet
PTS_ANOMALIES = [(2, 30), (1, 15)]                             # signalements stockage/prix abusif

TYPES_ANOMALIE_PERTINENTS = (TypeAnomalie.STOCKAGE_EXCESSIF, TypeAnomalie.PRIX_ABUSIF)

# pénurie
PTS_STOCK_CRITIQUE = [(Decimal("0.5"), 30), (Decimal("0.25"), 20), (Decimal("0.0001"), 10)]  # part de commerces en stock critique
PTS_COUVERTURE = [(Decimal("0.5"), 35), (Decimal("1"), 25), (Decimal("1.5"), 10)]            # stock central / demande (si <)
PTS_TENSION_LOCALE = 15
PTS_STOCK_NON_DECLARE = 10
PTS_INCIDENTS = [(3, 20), (1, 10)]

ZERO = Decimal("0")


# ======================================================================
# OUTILS
# ======================================================================
def normaliser(texte):
    """« Huile  Végétale » et « huile végétale » désignent le même produit."""
    return " ".join(str(texte).split()).casefold()


def _nombre(valeur, decimales=2):
    return round(float(valeur), decimales)


def _palier(valeur, paliers):
    """Points du premier palier atteint (`valeur >= seuil`), 0 sinon."""
    for seuil, points in paliers:
        if valeur >= seuil:
            return points
    return 0


def _gravite(points):
    return "ALERTE" if points >= 25 else "ATTENTION" if points >= 10 else "INFO"


def _signal(code, libelle, points, detail, produit=None, observe=None, reference=None, donnees=None):
    """Un signal explicable : règle, valeur observée, valeur de référence, points et données utilisées.

    `observe` / `reference` sont les deux valeurs comparées par la règle (None si non applicable) ;
    `donnees` regroupe les autres chiffres qui ont servi au calcul.
    """
    return {"code": code, "libelle": libelle, "points": points, "gravite": _gravite(points),
            "produit": produit, "detail": detail,
            "valeur_observee": None if observe is None else _nombre(observe),
            "valeur_reference": None if reference is None else _nombre(reference),
            "donnees": donnees or {}}


def _depasser_une_fois(sig_depassement, sig_cumul):
    """Évite de pénaliser deux fois la même quantité (dépassement du plafond ET cumul 30 jours).

    Renvoie le signal dont les points comptent ; l'autre passe à 0 point et dit pourquoi.
    À égalité, le dépassement de la demande elle-même est retenu.
    """
    if sig_depassement and sig_cumul:
        retenu, ecarte = ((sig_cumul, sig_depassement) if sig_cumul["points"] > sig_depassement["points"]
                          else (sig_depassement, sig_cumul))
        ecarte["donnees"]["points_non_comptes"] = ecarte["points"]
        ecarte["donnees"]["compte_dans"] = retenu["code"]
        ecarte["points"], ecarte["gravite"] = 0, _gravite(0)
        ecarte["detail"] += " Même quantité déjà pénalisée par « " + retenu["libelle"] + " » : non comptée deux fois."
        return retenu
    return sig_depassement or sig_cumul


def _fmt(n):
    """Nombre lisible en français : 1 250 ou 12,5."""
    n = Decimal(str(n))
    texte = f"{n:,.2f}".replace(",", " ").replace(".", ",")
    return texte[:-3] if texte.endswith(",00") else texte


# ======================================================================
# STOCK CENTRAL (lots des centres de distribution)
# ======================================================================
def stock_central():
    """Stock NATIONAL utilisable par produit (lots conformes et non périmés).

    Les centres n'ont pas de gouvernorat dans le modèle de données : le stock central ne peut
    donc pas être réparti par région sans inventer un rattachement. Il est rapproché des
    produits par le nom (même convention que le reste du projet).
    Renvoie (disponible: {nom normalisé: Decimal}, suivis: {noms normalisés ayant au moins un lot}).
    """
    aujourdhui = timezone.localdate()
    disponible, suivis = defaultdict(lambda: ZERO), set()
    for lot in RessourceSubventionnee.objects.only("type_ressource", "quantite_totale_lot",
                                                    "date_peremption", "conforme"):
        nom = normaliser(lot.type_ressource)
        suivis.add(nom)
        if lot.conforme and lot.date_peremption >= aujourdhui:
            disponible[nom] += lot.quantite_totale_lot
    return disponible, suivis


def demande_nationale_en_attente():
    """{produit_id: quantité totale demandée par toutes les demandes EN_ATTENTE}."""
    lignes = (LigneDemande.objects.filter(demande__statut=StatutDemande.EN_ATTENTE)
              .values("produit_id").annotate(total=Sum("quantite_demandee")))
    return {ligne["produit_id"]: ligne["total"] for ligne in lignes}


# ======================================================================
# 1) COMPORTEMENT D'UNE DEMANDE
# ======================================================================
class ContexteAnalyse:
    """Charge UNE FOIS les données nécessaires pour évaluer plusieurs demandes (évite N+1)."""

    def __init__(self, cibles, maintenant=None):
        self.maintenant = maintenant or timezone.now()
        cibles = list(cibles)
        dates = [d.date_demande for d in cibles] or [self.maintenant]
        debut = min(dates) - timedelta(days=max(JOURS_PAIRS, JOURS_ANOMALIES, JOURS_CUMUL))
        fin = max(dates)

        # les demandes annulées ne comptent pas dans l'historique, sauf si c'est la demande analysée
        demandes = (DemandeAllocation.objects
                    .filter(date_demande__gte=debut, date_demande__lte=fin)
                    .filter(~Q(statut=StatutDemande.ANNULEE) | Q(pk__in=[d.pk for d in cibles]))
                    .select_related("commerce__zone").prefetch_related("lignes__produit"))
        # historique par commerce, par (commerce, produit) et par (gouvernorat, produit)
        self.demandes_commerce = defaultdict(list)       # commerce_id -> [(date, demande_id)]
        self.lignes_commerce_produit = defaultdict(list)  # (commerce_id, produit_id) -> [(date, qte, demande_id)]
        self.lignes_zone_produit = defaultdict(list)      # (gouvernorat, produit_id) -> [(date, qte, commerce_id, demande_id)]
        for demande in demandes:
            gouvernorat = demande.commerce.zone.gouvernorat
            self.demandes_commerce[demande.commerce_id].append((demande.date_demande, demande.pk))
            for ligne in demande.lignes.all():
                self.lignes_commerce_produit[(demande.commerce_id, ligne.produit_id)].append(
                    (demande.date_demande, ligne.quantite_demandee, demande.pk))
                self.lignes_zone_produit[(gouvernorat, ligne.produit_id)].append(
                    (demande.date_demande, ligne.quantite_demandee, demande.commerce_id, demande.pk))

        self.stocks = {(s.commerce_id, s.produit_id): s for s in Stock.objects.all()}

        self.anomalies = defaultdict(list)               # commerce_id -> [(date, type)]
        for sig in SignalementAnomalie.objects.filter(commerce__isnull=False,
                                                      date_signalement__gte=debut,
                                                      date_signalement__lte=fin + timedelta(days=1)):
            self.anomalies[sig.commerce_id].append((sig.date_signalement, sig.type_anomalie))

        self.central_disponible, self.central_suivis = stock_central()
        self.attente_nationale = demande_nationale_en_attente()


def evaluer_demande(demande, ctx):
    """Évalue une demande : signaux chiffrés, score 0-100, niveau, données manquantes."""
    ref = demande.date_demande
    commerce = demande.commerce
    gouvernorat = commerce.zone.gouvernorat
    signaux, manquantes = [], []
    points_par_produit = defaultdict(int)
    lignes_resume = []

    for ligne in demande.lignes.all():
        produit = ligne.produit
        qte = ligne.quantite_demandee
        plafond = produit.plafond_ministere
        plafond_valide = plafond is not None and plafond > 0
        info = {"produit": produit.nom, "quantite_demandee": _nombre(qte),
                "plafond": _nombre(plafond) if plafond_valide else None, "ratio_plafond": None,
                "quantite_depassee": None,
                "stock_commerce": None, "stock_central_disponible": None,
                "demande_nationale_en_attente": None}

        sig_depassement = sig_cumul = None

        # --- dépassement du plafond officiel
        if plafond_valide:
            ratio = qte / plafond
            info["ratio_plafond"] = _nombre(ratio)
            info["quantite_depassee"] = _nombre(max(qte - plafond, ZERO))
            pts = _palier(ratio, PTS_DEPASSEMENT) or (PTS_DEPASSEMENT_LEGER if ratio > 1 else 0)
            if pts:
                signaux.append(_signal(
                    "DEPASSEMENT_PLAFOND", "Dépassement du plafond officiel", pts,
                    f"{_fmt(qte)} demandés pour un plafond de {_fmt(plafond)} ({_fmt(ratio)}× le plafond).",
                    produit.nom, observe=qte, reference=plafond,
                    donnees={"ratio": _nombre(ratio), "quantite_depassee": _nombre(qte - plafond)}))
                sig_depassement = signaux[-1]
        else:
            manquantes.append(f"Plafond officiel absent ou invalide pour « {produit.nom} » : "
                              "comparaison au plafond impossible.")

        # --- cumul sur 30 jours (seulement s'il y a eu d'autres demandes du même produit)
        historique = [(d, q, i) for d, q, i in ctx.lignes_commerce_produit[(demande.commerce_id, produit.pk)]
                      if ref - timedelta(days=JOURS_CUMUL) <= d <= ref]
        cumul = sum((q for _, q, _ in historique), ZERO)
        autres = len({i for _, _, i in historique} - {demande.pk})
        info["cumul_30j"] = _nombre(cumul)
        info["nb_demandes_30j_produit"] = len({i for _, _, i in historique})
        if plafond_valide and autres:
            ratio_cumul = cumul / plafond
            pts = _palier(ratio_cumul, PTS_CUMUL)
            if pts:
                signaux.append(_signal(
                    "CUMUL_30J", "Cumul élevé sur 30 jours", pts,
                    f"{_fmt(cumul)} demandés en {autres + 1} demandes sur {JOURS_CUMUL} jours, "
                    f"soit {_fmt(ratio_cumul)}× le plafond.", produit.nom, observe=cumul, reference=plafond,
                    donnees={"ratio": _nombre(ratio_cumul), "nb_demandes": autres + 1,
                             "fenetre_jours": JOURS_CUMUL}))
                sig_cumul = signaux[-1]
        # Dépassement et cumul mesurent le MÊME volume (la demande analysée fait partie du cumul) :
        # seul le plus sévère des deux est compté, l'autre reste affiché avec 0 point.
        retenu = _depasser_une_fois(sig_depassement, sig_cumul)
        if retenu:
            points_par_produit[produit.pk] += retenu["points"]

        # --- écart avec les autres commerces du gouvernorat
        pairs = [q for d, q, c, _ in ctx.lignes_zone_produit[(gouvernorat, produit.pk)]
                 if c != demande.commerce_id and ref - timedelta(days=JOURS_PAIRS) <= d <= ref]
        # le nombre de pairs n'est exposé que s'il sert (comparaison réellement faite) :
        # sinon il ferait changer l'empreinte des faits, donc invaliderait le cache, sans raison
        info["nb_pairs"] = len(pairs) if len(pairs) >= MIN_PAIRS else None
        info["mediane_pairs"] = None
        if len(pairs) >= MIN_PAIRS:
            mediane = median(pairs)
            info["mediane_pairs"] = _nombre(mediane)
            if mediane > 0:
                ecart = qte / mediane
                pts = _palier(ecart, PTS_PAIRS)
                if pts:
                    signaux.append(_signal(
                        "ECART_PAIRS", "Quantité très supérieure aux autres commerces", pts,
                        f"{_fmt(qte)} demandés alors que la médiane des autres commerces du gouvernorat "
                        f"est de {_fmt(mediane)} ({len(pairs)} demandes comparées, {_fmt(ecart)}×).",
                        produit.nom, observe=qte, reference=mediane,
                        donnees={"ratio": _nombre(ecart), "nb_pairs": len(pairs),
                                 "fenetre_jours": JOURS_PAIRS}))
                    points_par_produit[produit.pk] += pts
        else:
            manquantes.append(f"Comparaison avec les autres commerces impossible pour « {produit.nom} » "
                              f"(moins de {MIN_PAIRS} demandes comparables dans le gouvernorat).")

        # --- stock déclaré par le commerce
        stock = ctx.stocks.get((demande.commerce_id, produit.pk))
        if stock is None:
            manquantes.append(f"Stock du commerce non déclaré pour « {produit.nom} ».")
        else:
            info["stock_commerce"] = _nombre(stock.quantite)
            if plafond_valide and stock.quantite >= plafond:
                signaux.append(_signal(
                    "STOCK_COMMERCE_ELEVE", "Stock déjà élevé dans le commerce", PTS_STOCK_COMMERCE_ELEVE,
                    f"Le commerce déclare déjà {_fmt(stock.quantite)} en stock, soit au moins un plafond "
                    f"complet ({_fmt(plafond)}).", produit.nom, observe=stock.quantite, reference=plafond))
                points_par_produit[produit.pk] += PTS_STOCK_COMMERCE_ELEVE

        # --- stock central (contexte, sans points : ce n'est pas un comportement du commerçant)
        nom = normaliser(produit.nom)
        besoin = ctx.attente_nationale.get(produit.pk, ZERO)
        if nom in ctx.central_suivis:
            dispo = ctx.central_disponible.get(nom, ZERO)
            info["stock_central_disponible"] = _nombre(dispo)
            info["demande_nationale_en_attente"] = _nombre(besoin)
            if demande.statut == StatutDemande.EN_ATTENTE and dispo < besoin:
                signaux.append(_signal(
                    "STOCK_CENTRAL_INSUFFISANT", "Stock central insuffisant", 0,
                    f"Stock central utilisable : {_fmt(dispo)} pour {_fmt(besoin)} demandés en attente "
                    "(tous commerces confondus).", produit.nom, observe=dispo, reference=besoin))
        elif demande.statut == StatutDemande.EN_ATTENTE:
            manquantes.append(f"Aucun lot central enregistré pour « {produit.nom} » : "
                              "disponibilité centrale inconnue.")
        lignes_resume.append(info)

    if not lignes_resume:
        manquantes.append("La demande ne contient aucune ligne de produit.")

    # --- fréquence des demandes du commerce (niveau demande, comptée une seule fois)
    nb_14j = len({i for d, i in ctx.demandes_commerce[demande.commerce_id]
                  if ref - timedelta(days=JOURS_FREQUENCE) <= d <= ref})
    nb_90j = len({i for d, i in ctx.demandes_commerce[demande.commerce_id]
                  if ref - timedelta(days=JOURS_PAIRS) <= d <= ref})
    points_demande = _palier(nb_14j, PTS_FREQUENCE)
    if points_demande:
        signaux.append(_signal("FREQUENCE_ELEVEE", "Demandes très rapprochées", points_demande,
                               f"{nb_14j} demandes du même commerce en {JOURS_FREQUENCE} jours.",
                               observe=nb_14j, reference=PTS_FREQUENCE[-1][0],
                               donnees={"fenetre_jours": JOURS_FREQUENCE}))
    if nb_90j <= 1:
        manquantes.append("Aucun historique de demandes antérieures pour ce commerce.")

    # --- signalements d'anomalies liés au commerce
    liees = [t for d, t in ctx.anomalies[demande.commerce_id]
             if ref - timedelta(days=JOURS_ANOMALIES) <= d <= ref + timedelta(days=1)]
    anomalies = {t: liees.count(t) for t in set(liees)}
    pertinentes = sum(n for t, n in anomalies.items() if t in TYPES_ANOMALIE_PERTINENTS)
    pts_anomalies = _palier(pertinentes, PTS_ANOMALIES)
    if pts_anomalies:
        points_demande += pts_anomalies
        signaux.append(_signal(
            "ANOMALIES_LIEES", "Signalements d'anomalies sur ce commerce", pts_anomalies,
            f"{pertinentes} signalement(s) de stockage excessif ou de prix abusif "
            f"sur les {JOURS_ANOMALIES} derniers jours (signalements d'inspecteurs : "
            "les données ne contiennent pas de statut de confirmation, ils ne sont pas tous vérifiés).",
            observe=pertinentes, reference=PTS_ANOMALIES[-1][0],
            donnees={"fenetre_jours": JOURS_ANOMALIES, "types": sorted(TYPES_ANOMALIE_PERTINENTS)}))

    score = min(100, max(points_par_produit.values(), default=0) + points_demande)
    signaux.sort(key=lambda s: -s["points"])
    return {
        "demande_id": demande.pk,
        "statut": demande.statut,
        "date_demande": demande.date_demande.isoformat(),
        "gouvernorat": gouvernorat,
        "commerce_id": demande.commerce_id,
        "lignes": lignes_resume,
        "historique": {"demandes_14j": nb_14j, "demandes_90j": nb_90j, "anomalies_90j": anomalies},
        "signaux": signaux,
        "score_regles": score,
        "niveau_regles": niveau_pour_score(score),
        "donnees_manquantes": manquantes,
        "score_legitime_existant": _nombre(demande.score_legitime),
    }


def evaluer_demandes(demandes, maintenant=None):
    """Évalue plusieurs demandes avec un seul chargement de données. {demande_id: évaluation}."""
    demandes = list(demandes)
    ctx = ContexteAnalyse(demandes, maintenant)
    return {d.pk: evaluer_demande(d, ctx) for d in demandes}


# ======================================================================
# 2) RISQUE DE PÉNURIE PAR GOUVERNORAT
# ======================================================================
LIMITES_PENURIE = [
    "Couverture en jours non calculable : les ventes des commerces ne sont pas enregistrées.",
    "Le stock central est national : les centres de distribution n'ont pas de gouvernorat "
    "dans les données, aucune répartition régionale n'est supposée.",
    "Les réservations de stock par des opérations logistiques ne sont pas prises en compte.",
]


def evaluer_penurie(gouvernorat=None, produit_id=None, maintenant=None):
    """Risque de pénurie par (gouvernorat, produit) à partir des données réelles.

    Un couple n'est évalué que s'il y a une demande en attente ou un commerce en stock critique.
    Renvoie {"cellules": [...triées par score décroissant], "gouvernorats": [...], "limites": [...]}.
    """
    maintenant = maintenant or timezone.now()
    commerces = list(Commerce.objects.select_related("zone"))
    par_gouvernorat = defaultdict(list)
    for commerce in commerces:
        par_gouvernorat[commerce.zone.gouvernorat].append(commerce)

    stocks = defaultdict(list)                       # (gouvernorat, produit_id) -> [Stock]
    noms_produit = {}
    for stock in Stock.objects.select_related("commerce__zone", "produit"):
        stocks[(stock.commerce.zone.gouvernorat, stock.produit_id)].append(stock)
        noms_produit[stock.produit_id] = stock.produit.nom

    attente = defaultdict(list)                      # (gouvernorat, produit_id) -> [(commerce_id, qte, demande_id)]
    for ligne in (LigneDemande.objects.filter(demande__statut=StatutDemande.EN_ATTENTE)
                  .select_related("demande__commerce__zone", "produit")):
        gouv = ligne.demande.commerce.zone.gouvernorat
        attente[(gouv, ligne.produit_id)].append(
            (ligne.demande.commerce_id, ligne.quantite_demandee, ligne.demande_id))
        noms_produit[ligne.produit_id] = ligne.produit.nom

    incidents = defaultdict(lambda: defaultdict(int))  # gouvernorat -> type -> n
    depuis = maintenant - timedelta(days=JOURS_ANOMALIES)
    for sig in SignalementAnomalie.objects.filter(commerce__isnull=False, date_signalement__gte=depuis
                                                   ).select_related("commerce__zone"):
        incidents[sig.commerce.zone.gouvernorat][sig.type_anomalie] += 1

    disponible, suivis = stock_central()
    besoin_national = demande_nationale_en_attente()

    cles = set(attente) | {k for k, v in stocks.items() if any(s.est_critique for s in v)}
    cellules = []
    for gouv, pid in cles:
        if gouvernorat and gouv != gouvernorat:
            continue
        if produit_id and pid != produit_id:
            continue
        nom = noms_produit[pid]
        lignes = attente.get((gouv, pid), [])
        stocks_cellule = stocks.get((gouv, pid), [])
        demande = sum((q for _, q, _ in lignes), ZERO)
        stock_total = sum((s.quantite for s in stocks_cellule), ZERO)
        nb_critiques = sum(1 for s in stocks_cellule if s.est_critique)
        nb_commerces = len(par_gouvernorat.get(gouv, []))
        signaux, manquantes = [], []

        if stocks_cellule:
            part = Decimal(nb_critiques) / Decimal(len(stocks_cellule))
            pts = _palier(part, PTS_STOCK_CRITIQUE)
            if pts:
                signaux.append(_signal(
                    "STOCK_CRITIQUE", "Commerces en stock critique", pts,
                    f"{nb_critiques} commerce(s) sur {len(stocks_cellule)} ayant déclaré un stock "
                    f"sont à leur seuil critique ou en dessous.", nom))
            if lignes and stock_total < demande:
                signaux.append(_signal(
                    "TENSION_LOCALE", "Demande supérieure au stock des commerces", PTS_TENSION_LOCALE,
                    f"{_fmt(demande)} demandés en attente pour {_fmt(stock_total)} en stock déclaré "
                    "dans le gouvernorat.", nom))
        elif lignes:
            signaux.append(_signal(
                "STOCK_NON_DECLARE", "Aucun stock déclaré dans le gouvernorat", PTS_STOCK_NON_DECLARE,
                f"Des demandes sont en attente ({_fmt(demande)}) mais aucun commerce du gouvernorat "
                "n'a déclaré de stock pour ce produit.", nom))
            manquantes.append("Stock des commerces du gouvernorat non déclaré pour ce produit.")

        cle_nom = normaliser(nom)
        besoin = besoin_national.get(pid, ZERO)
        couverture, dispo = None, None
        if cle_nom in suivis:
            dispo = disponible.get(cle_nom, ZERO)
            if besoin > 0:
                couverture = dispo / besoin
                pts = next((p for seuil, p in PTS_COUVERTURE if couverture < seuil), 0)
                if pts:
                    signaux.append(_signal(
                        "COUVERTURE_CENTRALE", "Stock central insuffisant face à la demande", pts,
                        f"Stock central national utilisable : {_fmt(dispo)} pour {_fmt(besoin)} demandés "
                        f"en attente au niveau national (couverture {_fmt(couverture * 100)} %).", nom))
        else:
            manquantes.append(f"Aucun lot central enregistré pour « {nom} » : "
                              "disponibilité centrale inconnue.")

        types = incidents.get(gouv, {})
        nb_incidents = sum(n for t, n in types.items() if t in TYPES_ANOMALIE_PERTINENTS)
        pts = _palier(nb_incidents, PTS_INCIDENTS)
        if pts:
            signaux.append(_signal(
                "INCIDENTS_REGION", "Incidents signalés dans le gouvernorat", pts,
                f"{nb_incidents} signalement(s) de stockage excessif ou de prix abusif sur "
                f"{JOURS_ANOMALIES} jours dans ce gouvernorat."))

        score = min(100, sum(s["points"] for s in signaux))
        signaux.sort(key=lambda s: -s["points"])
        cellules.append({
            "gouvernorat": gouv, "produit_id": pid, "produit": nom,
            "demande_en_attente": _nombre(demande),
            "nb_demandes_en_attente": len({i for _, _, i in lignes}),
            "nb_commerces_demandeurs": len({c for c, _, _ in lignes}),
            "stock_commerces": _nombre(stock_total),
            "nb_commerces_avec_stock": len(stocks_cellule),
            "nb_commerces_stock_critique": nb_critiques,
            "nb_commerces_gouvernorat": nb_commerces,
            "stock_central_disponible": None if dispo is None else _nombre(dispo),
            "demande_nationale_en_attente": _nombre(besoin),
            "couverture_centrale": None if couverture is None else _nombre(couverture),
            "incidents_90j": {t: n for t, n in types.items()},
            "signaux": signaux, "score_regles": score, "niveau_regles": niveau_pour_score(score),
            "donnees_manquantes": manquantes,
        })

    cellules.sort(key=lambda c: (-c["score_regles"], c["gouvernorat"], c["produit"]))
    return {"cellules": cellules, "gouvernorats": _resume_gouvernorats(par_gouvernorat, cellules,
                                                                       gouvernorat),
            "limites": LIMITES_PENURIE}


def _resume_gouvernorats(par_gouvernorat, cellules, filtre):
    """Un point par gouvernorat pour la carte, avec les VRAIES coordonnées des commerces."""
    resume = []
    for nom, commerces in sorted(par_gouvernorat.items()):
        if filtre and nom != filtre:
            continue
        gps = [(float(c.latitude), float(c.longitude)) for c in commerces
               if c.latitude is not None and c.longitude is not None]
        propres = [c for c in cellules if c["gouvernorat"] == nom]
        score = max((c["score_regles"] for c in propres), default=0)
        resume.append({
            "gouvernorat": nom,
            "latitude": round(sum(p[0] for p in gps) / len(gps), 5) if gps else None,
            "longitude": round(sum(p[1] for p in gps) / len(gps), 5) if gps else None,
            "nb_commerces": len(commerces),
            "nb_produits_evalues": len(propres),
            "nb_produits_a_risque": sum(1 for c in propres if c["niveau_regles"] != "FAIBLE"),
            "score_regles": score, "niveau_regles": niveau_pour_score(score) if propres else None,
        })
    return resume
