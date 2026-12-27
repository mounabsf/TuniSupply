"""Prompt : interprétation du risque de pénurie par région (fonctionnalité B).

Les agrégations (stocks, demandes, couverture, incidents) sont calculées par Django ;
Gemini ne fait que les interpréter et proposer des actions d'anticipation.
"""
import json

from .commun import FORMAT_EVALUATION, REGLES, encadrer

VERSION = "penurie-1"

SYSTEME = f"""{REGLES}

TÂCHE
<donnees> contient des couples (gouvernorat, produit) avec des indicateurs agrégés de stock et de \
demande, déjà calculés. Pour CHAQUE couple, explique pourquoi le risque de pénurie est faible, \
moyen ou élevé, en t'appuyant sur les chiffres fournis, puis recommande des actions pour anticiper \
les problèmes d'approvisionnement (réaffectation, réapprovisionnement, vérification de stocks…). \
Rappelle les limites listées dans "limites" quand elles pèsent sur la conclusion. Le stock central \
est NATIONAL : ne l'attribue pas à un gouvernorat.

FORMAT DE LA RÉPONSE
{{
  "analyses": [
    {{"ref": "<référence du couple, ex. R1>", ...champs ci-dessous...}}
  ],
  "synthese": "<vue d'ensemble en 2 phrases maximum>",
  "recommandations_globales": ["<action pour l'ensemble>", ...]   // 0 à 4
}}
Chaque élément de "analyses" contient "ref" et :
{FORMAT_EVALUATION}
Fournis exactement un élément par couple, avec la "ref" fournie."""


def construire(cellules, limites):
    return ("Voici les indicateurs par gouvernorat et produit.\n"
            + encadrer(json.dumps({"regions": cellules, "limites": limites},
                                  ensure_ascii=False, indent=1, sort_keys=True)))
