"""Analyse avancée des stocks des centres de distribution.

Deux fonctions métier, SANS aucune intelligence artificielle :

  1. calculer_alertes_penurie -> « Suivre les stocks globaux et générer des alertes de pénurie »
  2. detecter_incoherences    -> « Détection d'incohérences de volume dans les stocks de gros »

Principe : des règles explicites, chiffrées et vérifiables (seuils, ratios, médianes).
Chaque résultat est accompagné d'un message en français qui explique le calcul.

Ce module est volontairement indépendant de Django : il travaille sur de simples objets
(LotInfo, CentreInfo). On peut donc le tester sans base de données.
Tous les paramètres modifiables sont regroupés juste en dessous.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

# ======================================================================
# PARAMÈTRES (on peut les ajuster ici, tout le reste s'adapte)
# ======================================================================
HORIZON_JOURS = 30                        # un lot qui périme dans moins de 30 j est « à risque »

# --- alertes de pénurie : le stock est comparé au seuil critique du type de ressource
RATIO_CRITIQUE = Decimal("0.5")           # moins de 50 % du seuil      -> niveau CRITIQUE
RATIO_SEUIL = Decimal("1")                # moins de 100 % du seuil     -> niveau ÉLEVÉ
RATIO_PROCHE = Decimal("1.25")            # moins de 125 % du seuil     -> niveau MOYEN
RATIO_SURVEILLANCE = Decimal("1.5")       # moins de 150 % du seuil     -> niveau FAIBLE (à surveiller)

# --- incohérences de volume
MIN_LOTS_COMPARAISON = 3                  # nombre minimum d'AUTRES lots du même type pour comparer
FACTEUR_ABERRANT = Decimal("5")           # lot > 5 x la médiane des autres lots   -> MOYEN
FACTEUR_ABERRANT_FORT = Decimal("10")     # lot > 10 x la médiane                  -> ÉLEVÉ
FACTEUR_FAIBLE = Decimal("0.1")           # lot < 10 % de la médiane               -> FAIBLE
TAUX_DEPASSEMENT_CRITIQUE = Decimal("1.2")  # centre rempli à plus de 120 %        -> CRITIQUE (sinon ÉLEVÉ)
PART_NON_UTILISABLE = Decimal("0.2")      # 20 % du volume d'un centre inutilisable -> MOYEN
PART_NON_UTILISABLE_FORTE = Decimal("0.5")  # 50 %                                 -> ÉLEVÉ

# Niveaux d'urgence (mêmes valeurs que l'énumération « Urgence » du diagramme de classes)
FAIBLE, MOYENNE, ELEVEE, CRITIQUE = "FAIBLE", "MOYENNE", "ELEVEE", "CRITIQUE"
NIVEAUX = (CRITIQUE, ELEVEE, MOYENNE, FAIBLE)          # du plus grave au moins grave
NIVEAUX_LIBELLES = {FAIBLE: "Faible", MOYENNE: "Moyenne", ELEVEE: "Élevée", CRITIQUE: "Critique"}
_RANG = {FAIBLE: 0, MOYENNE: 1, ELEVEE: 2, CRITIQUE: 3}

ZERO = Decimal("0")

NATURES_LIBELLES = {
    "ACTUELLE": "Sous le seuil critique",
    "PREVUE": f"Pénurie prévue sous {HORIZON_JOURS} jours",
    "A_SURVEILLER": "À surveiller",
}


# ======================================================================
# OBJETS D'ENTRÉE
# ======================================================================
@dataclass(frozen=True)
class LotInfo:
    id: int
    id_lot: str
    centre_id: int
    centre_nom: str
    type_ressource: str
    quantite: Decimal
    date_peremption: date
    conforme: bool = True

    def est_perime(self, aujourdhui):
        return self.date_peremption < aujourdhui

    def est_utilisable(self, aujourdhui):
        """Un lot est utilisable s'il est conforme ET pas encore périmé."""
        return self.conforme and not self.est_perime(aujourdhui)

    def expire_bientot(self, aujourdhui):
        """Même règle que le badge « Expire bientôt » de la liste : moins de 30 jours."""
        return self.date_peremption < aujourdhui + timedelta(days=HORIZON_JOURS)


@dataclass(frozen=True)
class CentreInfo:
    id: int
    nom: str
    capacite: Decimal


# ======================================================================
# OUTILS
# ======================================================================
def normaliser(texte):
    """« Huile  Végétale » et « huile végétale » désignent le même type de ressource."""
    return " ".join(str(texte).split()).casefold()


def _fmt(n):
    """Nombre au format français : 12 345 ou 12 345,5"""
    n = Decimal(n)
    texte = f"{n:,.2f}".replace(",", " ").replace(".", ",")
    return texte[:-3] if texte.endswith(",00") else texte


def _pct(ratio):
    return int((Decimal(ratio) * 100).quantize(Decimal("1")))


def _num(n):
    return float(Decimal(n).quantize(Decimal("0.01")))


def _niveau_ratio(ratio):
    """Niveau d'urgence selon la part du seuil encore disponible (à appeler si ratio < 150 %)."""
    if ratio < RATIO_CRITIQUE:
        return CRITIQUE
    if ratio < RATIO_SEUIL:
        return ELEVEE
    if ratio < RATIO_PROCHE:
        return MOYENNE
    return FAIBLE


def resume_par_niveau(elements):
    """Nombre d'éléments par niveau d'urgence : {'CRITIQUE': 1, ..., 'total': 4}."""
    compte = {niveau: 0 for niveau in NIVEAUX}
    for e in elements:
        compte[e["niveau"]] += 1
    compte["total"] = len(elements)
    return compte


# ======================================================================
# 1) ALERTES DE PÉNURIE
# ======================================================================
def _type_vide(nom):
    return {"nom": nom, "total": ZERO, "utilisable": ZERO, "projete": ZERO, "centres": {}, "a_risque": []}


def calculer_alertes_penurie(lots, seuils, aujourdhui):
    """Compare le stock de chaque type de ressource à son seuil critique.

    lots     : liste de LotInfo
    seuils   : dict {type de ressource: seuil critique}
    Retourne : (alertes triées de la plus grave à la moins grave, types de ressource sans seuil)

    Pour chaque type :
      stock utilisable = lots conformes et non périmés, tous centres confondus
      stock projeté    = stock utilisable moins les lots qui périment dans les 30 prochains jours
      - utilisable < seuil          -> alerte ACTUELLE  (critique si < 50 % du seuil, sinon élevée)
      - projeté    < seuil          -> alerte PREVUE    (élevée : le stock existe encore aujourd'hui)
      - utilisable < 150 % du seuil -> alerte A_SURVEILLER (moyenne puis faible)
    """
    seuils_norm = {normaliser(nom): (nom, Decimal(valeur)) for nom, valeur in seuils.items()}

    types = {}
    for lot in lots:
        t = types.setdefault(normaliser(lot.type_ressource), _type_vide(lot.type_ressource))
        t["total"] += lot.quantite
        if not lot.est_utilisable(aujourdhui):
            continue
        t["utilisable"] += lot.quantite
        t["centres"][lot.centre_nom] = t["centres"].get(lot.centre_nom, ZERO) + lot.quantite
        if lot.expire_bientot(aujourdhui):
            t["a_risque"].append(lot)
        else:
            t["projete"] += lot.quantite

    alertes = []
    for cle, (nom, seuil) in seuils_norm.items():
        if seuil <= 0:
            continue
        t = types.get(cle) or _type_vide(nom)
        u, p, total = t["utilisable"], t["projete"], t["total"]
        ratio_u, ratio_p = u / seuil, p / seuil

        if ratio_u < RATIO_SEUIL:
            nature, niveau = "ACTUELLE", _niveau_ratio(ratio_u)
            if u == 0:
                message = f"Rupture de stock : aucune unité utilisable de {nom} (seuil critique : {_fmt(seuil)})."
            else:
                message = (f"Le stock utilisable de {nom} ({_fmt(u)}) est sous le seuil critique de "
                           f"{_fmt(seuil)} : il ne représente que {_pct(ratio_u)} % du seuil.")
            if total > u:
                message += (f" Le stock enregistré ({_fmt(total)}) comprend {_fmt(total - u)} unités "
                            f"périmées ou non conformes.")
        elif ratio_p < RATIO_SEUIL:
            nature = "PREVUE"
            niveau = min(_niveau_ratio(ratio_p), ELEVEE, key=_RANG.get)
            message = (f"Le stock de {nom} passera sous le seuil critique d'ici {HORIZON_JOURS} jours : "
                       f"{_fmt(u)} aujourd'hui, mais {_fmt(u - p)} unités arrivent à péremption, "
                       f"il n'en restera que {_fmt(p)} (seuil : {_fmt(seuil)}).")
        elif ratio_u < RATIO_SURVEILLANCE:
            nature, niveau = "A_SURVEILLER", _niveau_ratio(ratio_u)
            message = (f"Le stock de {nom} approche du seuil critique : {_fmt(u)} pour un seuil de "
                       f"{_fmt(seuil)} ({_pct(ratio_u)} %).")
        else:
            continue

        alertes.append({
            "type_ressource": nom,
            "niveau": niveau,
            "niveau_label": NIVEAUX_LIBELLES[niveau],
            "nature": nature,
            "nature_label": NATURES_LIBELLES[nature],
            "message": message,
            "seuil_critique": _num(seuil),
            "stock_enregistre": _num(total),
            "stock_utilisable": _num(u),
            "stock_projete": _num(p),
            "taux_seuil": _pct(ratio_u),
            "centres": [{"centre_nom": c, "quantite": _num(q)}
                        for c, q in sorted(t["centres"].items(), key=lambda x: -x[1])],
            "lots_a_risque": [{"id_lot": l.id_lot, "centre_nom": l.centre_nom, "quantite": _num(l.quantite),
                               "jours_restants": (l.date_peremption - aujourdhui).days}
                              for l in sorted(t["a_risque"], key=lambda l: l.date_peremption)],
            "_tri": min(ratio_u, ratio_p),
        })

    alertes.sort(key=lambda a: (-_RANG[a["niveau"]], a["_tri"], a["type_ressource"]))
    for a in alertes:
        del a["_tri"]

    sans_seuil = sorted(t["nom"] for cle, t in types.items() if cle not in seuils_norm)
    return alertes, sans_seuil


REGLES_ALERTES = [
    {"code": "STOCK_UTILISABLE", "titre": "Stock utilisable",
     "description": "Pour chaque type de ressource, on additionne les lots conformes et non périmés de tous les "
                    "centres. Les lots périmés ou non conformes ne comptent pas : ils ne peuvent pas être distribués."},
    {"code": "SEUIL", "titre": "Seuil critique",
     "description": f"Chaque type de ressource a un seuil critique (page « Seuils de pénurie »). Sous ce seuil, "
                    f"une alerte est générée : critique en dessous de {_pct(RATIO_CRITIQUE)} % du seuil, "
                    f"élevée entre {_pct(RATIO_CRITIQUE)} % et {_pct(RATIO_SEUIL)} %."},
    {"code": "PROJECTION", "titre": "Pénurie prévue",
     "description": f"Même au-dessus du seuil, on retire les lots qui arrivent à péremption dans les "
                    f"{HORIZON_JOURS} prochains jours. Si le stock restant passe sous le seuil, une alerte "
                    f"« pénurie prévue » (niveau élevé) est générée à l'avance."},
    {"code": "SURVEILLANCE", "titre": "Zone de surveillance",
     "description": f"Entre {_pct(RATIO_SEUIL)} % et {_pct(RATIO_SURVEILLANCE)} % du seuil, le stock est à "
                    f"surveiller : niveau moyen jusqu'à {_pct(RATIO_PROCHE)} %, faible au-delà."},
]


# ======================================================================
# 2) INCOHÉRENCES DE VOLUME
# ======================================================================
def _incoherence(code, titre, niveau, centre_nom, message, lots, valeur, reference=None, taux=None):
    return {
        "code": code,
        "titre": titre,
        "niveau": niveau,
        "niveau_label": NIVEAUX_LIBELLES[niveau],
        "centre_nom": centre_nom,
        "message": message,
        "lots": list(lots),
        "valeur": _num(valeur),
        "reference": None if reference is None else _num(reference),
        "taux": taux,
    }


def _par_centre(lots):
    groupes = {}
    for lot in lots:
        groupes.setdefault(lot.centre_id, []).append(lot)
    return groupes


def _depassements_capacite(lots, centres):
    """Le volume enregistré dans un centre dépasse sa capacité de stockage."""
    resultats = []
    par_centre = _par_centre(lots)
    for centre in centres:
        lots_centre = par_centre.get(centre.id, [])
        total = sum((l.quantite for l in lots_centre), ZERO)
        if centre.capacite <= 0 or total <= centre.capacite:
            continue
        taux = total / centre.capacite
        niveau = CRITIQUE if taux >= TAUX_DEPASSEMENT_CRITIQUE else ELEVEE
        resultats.append(_incoherence(
            "DEPASSEMENT_CAPACITE", "Dépassement de capacité", niveau, centre.nom,
            f"Le centre {centre.nom} enregistre {_fmt(total)} unités pour une capacité de "
            f"{_fmt(centre.capacite)} ({_pct(taux)} %), soit {_fmt(total - centre.capacite)} unités de trop : "
            f"une quantité est mal saisie ou la capacité n'est plus à jour.",
            [l.id_lot for l in lots_centre], total, centre.capacite, _pct(taux)))
    return resultats


def _quantites_aberrantes(lots):
    """Un lot est sans commune mesure avec les autres lots du même type de ressource.

    On compare à la MÉDIANE des autres lots (et non à la moyenne, qui serait tirée par le lot suspect).
    """
    resultats = []
    par_type = {}
    for lot in lots:
        par_type.setdefault(normaliser(lot.type_ressource), []).append(lot)

    for groupe in par_type.values():
        for lot in groupe:
            autres = [l.quantite for l in groupe if l.id != lot.id]
            if len(autres) < MIN_LOTS_COMPARAISON:
                continue
            mediane = median(autres)
            if mediane <= 0:
                continue
            ratio = lot.quantite / mediane
            if ratio >= FACTEUR_ABERRANT:
                niveau = ELEVEE if ratio >= FACTEUR_ABERRANT_FORT else MOYENNE
                fois = f"{ratio:.1f}".replace(".", ",")
                message = (f"Le lot {lot.id_lot} ({lot.type_ressource}, {lot.centre_nom}) contient "
                           f"{_fmt(lot.quantite)} unités, soit {fois} fois la médiane des autres lots de "
                           f"{lot.type_ressource} ({_fmt(mediane)}) : volume anormalement élevé, "
                           f"vérifier la saisie.")
            elif ratio <= FACTEUR_FAIBLE:
                niveau = FAIBLE
                message = (f"Le lot {lot.id_lot} ({lot.type_ressource}, {lot.centre_nom}) ne contient que "
                           f"{_fmt(lot.quantite)} unités, soit {_pct(ratio)} % de la médiane des autres lots de "
                           f"{lot.type_ressource} ({_fmt(mediane)}) : volume anormalement faible, "
                           f"vérifier la saisie.")
            else:
                continue
            resultats.append(_incoherence("QUANTITE_ABERRANTE", "Volume de lot aberrant", niveau,
                                          lot.centre_nom, message, [lot.id_lot], lot.quantite, mediane))
    return resultats


def _doubles_saisies(lots):
    """Deux lots d'un même centre ont le même type, la même quantité et la même date de péremption."""
    resultats = []
    groupes = {}
    for lot in lots:
        cle = (lot.centre_id, normaliser(lot.type_ressource), lot.quantite, lot.date_peremption)
        groupes.setdefault(cle, []).append(lot)
    for groupe in groupes.values():
        if len(groupe) < 2:
            continue
        premier = groupe[0]
        numeros = ", ".join(l.id_lot for l in groupe)
        resultats.append(_incoherence(
            "DOUBLE_SAISIE", "Doublon probable", MOYENNE, premier.centre_nom,
            f"Les lots {numeros} du centre {premier.centre_nom} ont le même type ({premier.type_ressource}), "
            f"la même quantité ({_fmt(premier.quantite)}) et la même date de péremption "
            f"({premier.date_peremption.strftime('%d/%m/%Y')}) : le volume est probablement compté deux fois.",
            [l.id_lot for l in groupe], sum((l.quantite for l in groupe), ZERO), premier.quantite))
    return resultats


def _volumes_non_utilisables(lots, aujourdhui):
    """Une part importante du volume enregistré d'un centre est périmée ou non conforme."""
    resultats = []
    for lots_centre in _par_centre(lots).values():
        total = sum((l.quantite for l in lots_centre), ZERO)
        inutilisables = [l for l in lots_centre if not l.est_utilisable(aujourdhui)]
        perdu = sum((l.quantite for l in inutilisables), ZERO)
        if total <= 0 or perdu / total < PART_NON_UTILISABLE:
            continue
        part = perdu / total
        niveau = ELEVEE if part >= PART_NON_UTILISABLE_FORTE else MOYENNE
        nom = lots_centre[0].centre_nom
        resultats.append(_incoherence(
            "VOLUME_NON_UTILISABLE", "Volume enregistré ≠ volume utilisable", niveau, nom,
            f"{_pct(part)} % du volume enregistré au centre {nom} ({_fmt(perdu)} sur {_fmt(total)} unités) est "
            f"périmé ou non conforme : le stock réellement disponible n'est que de {_fmt(total - perdu)}.",
            [l.id_lot for l in inutilisables], perdu, total, _pct(part)))
    return resultats


def detecter_incoherences(lots, centres, aujourdhui):
    """Applique les 4 règles de contrôle et retourne les incohérences, de la plus grave à la moins grave."""
    lots = list(lots)
    resultats = (_depassements_capacite(lots, centres)
                 + _quantites_aberrantes(lots)
                 + _doubles_saisies(lots)
                 + _volumes_non_utilisables(lots, aujourdhui))
    resultats.sort(key=lambda r: (-_RANG[r["niveau"]], r["centre_nom"], r["code"]))
    return resultats


REGLES_INCOHERENCES = [
    {"code": "DEPASSEMENT_CAPACITE", "titre": "Dépassement de capacité",
     "description": f"Le total des lots d'un centre ne doit pas dépasser sa capacité de stockage. Au-delà, "
                    f"niveau élevé ; à partir de {_pct(TAUX_DEPASSEMENT_CRITIQUE)} % de la capacité, niveau critique."},
    {"code": "QUANTITE_ABERRANTE", "titre": "Volume de lot aberrant",
     "description": f"Un lot est comparé à la médiane des autres lots du même type (au moins "
                    f"{MIN_LOTS_COMPARAISON} autres lots). À plus de {int(FACTEUR_ABERRANT)} fois la médiane : "
                    f"niveau moyen ; à plus de {int(FACTEUR_ABERRANT_FORT)} fois : niveau élevé ; sous "
                    f"{_pct(FACTEUR_FAIBLE)} % de la médiane : niveau faible. La médiane n'est pas faussée par le "
                    f"lot suspect, contrairement à la moyenne."},
    {"code": "DOUBLE_SAISIE", "titre": "Doublon probable",
     "description": "Deux lots d'un même centre avec le même type, la même quantité et la même date de "
                    "péremption sont signalés : le volume est probablement compté deux fois."},
    {"code": "VOLUME_NON_UTILISABLE", "titre": "Volume enregistré ≠ volume utilisable",
     "description": f"Si au moins {_pct(PART_NON_UTILISABLE)} % du volume d'un centre est périmé ou non conforme, "
                    f"le stock affiché est trompeur : niveau moyen, puis élevé à partir de "
                    f"{_pct(PART_NON_UTILISABLE_FORTE)} %."},
]