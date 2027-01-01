"""Construction des faits ENVOYÉS à Gemini : anonymisation obligatoire.

Ce que Gemini reçoit : produits, quantités, plafonds, stocks, gouvernorat, compteurs d'historique,
signaux chiffrés et références temporaires (D1, C1, R1…) qui n'existent que le temps de l'appel.

Ce que Gemini ne reçoit JAMAIS : nom du commerçant ou du commerce, adresse, téléphone, e-mail,
identifiants de base de données, coordonnées GPS, ni aucun texte libre saisi par un utilisateur
(description d'un signalement, par exemple), qui pourrait contenir des données personnelles
ou des consignes cherchant à détourner le modèle.
"""
import re
import hashlib
import json


def faits_demande(evaluation):
    """Faits d'une demande, sans aucun identifiant. Sert aussi à calculer l'empreinte."""
    return {
        "statut": evaluation["statut"],
        "gouvernorat": evaluation["gouvernorat"],
        "lignes": evaluation["lignes"],
        "historique": evaluation["historique"],
        "signaux": [{k: s[k] for k in ("code", "libelle", "points", "produit", "detail")}
                    for s in evaluation["signaux"]],
        "score_conformite_plafonds": evaluation["score_legitime_existant"],
        "score_regles": evaluation["score_regles"],
        "niveau_regles": evaluation["niveau_regles"],
        "donnees_manquantes": evaluation["donnees_manquantes"],
    }


def faits_cellule(cellule):
    """Faits d'un couple (gouvernorat, produit) : agrégats uniquement, aucun commerce."""
    champs = ("gouvernorat", "produit", "demande_en_attente", "nb_demandes_en_attente",
              "nb_commerces_demandeurs", "stock_commerces", "nb_commerces_avec_stock",
              "nb_commerces_stock_critique", "nb_commerces_gouvernorat", "stock_central_disponible",
              "demande_nationale_en_attente", "couverture_centrale", "incidents_90j",
              "score_regles", "niveau_regles", "donnees_manquantes")
    faits = {c: cellule[c] for c in champs}
    faits["signaux"] = [{k: s[k] for k in ("code", "libelle", "points", "detail")}
                        for s in cellule["signaux"]]
    return faits


def empreinte(version_prompt, faits):
    """Empreinte stable des faits : change si les données OU le prompt changent."""
    brut = json.dumps([version_prompt, faits], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(brut.encode("utf-8")).hexdigest()


class Pseudonymes:
    """Références temporaires (D1, D2, C1…) pour un appel, avec correspondance inverse."""

    def __init__(self):
        self._vers_ref, self._vers_reel = {}, {}

    def ref(self, prefixe, reel):
        cle = (prefixe, reel)
        if cle not in self._vers_ref:
            nombre = sum(1 for p, _ in self._vers_ref if p == prefixe) + 1
            self._vers_ref[cle] = f"{prefixe}{nombre}"
            self._vers_reel[self._vers_ref[cle]] = reel
        return self._vers_ref[cle]

    def reel(self, ref):
        return self._vers_reel.get(ref)

    def refs(self, prefixe):
        return [r for r in self._vers_reel if r.startswith(prefixe)]

    def rendre_lisible(self, texte, libelle_de):
        """Remplace les références temporaires d'un texte par des libellés neutres (sans identité).

        `libelle_de(ref, reel)` renvoie le libellé à afficher (ou None pour laisser la référence).
        Les pseudonymes ne sont valables que le temps d'un appel : ils n'ont aucun sens pour l'utilisateur.
        """
        if not isinstance(texte, str):
            return texte
        for ref in sorted(self._vers_reel, key=len, reverse=True):
            libelle = libelle_de(ref, self._vers_reel[ref])
            if libelle:
                texte = re.sub(rf"(?<![A-Za-z0-9]){re.escape(ref)}(?![A-Za-z0-9])", libelle, texte)
        return texte
