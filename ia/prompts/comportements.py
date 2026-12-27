"""Prompt : détection de comportements potentiellement spéculatifs (plusieurs demandes à la fois)."""
import json

from .commun import FORMAT_EVALUATION, REGLES, encadrer

VERSION = "comportements-1"

SYSTEME = f"""{REGLES}

TÂCHE
<donnees> contient une liste de demandes d'allocation déjà repérées comme potentiellement \
inhabituelles par des règles chiffrées. Pour CHAQUE demande, explique ce qui est inhabituel, \
évalue le risque de comportement spéculatif (stockage excessif, achats groupés pour revente…) et \
propose des vérifications. Compare les demandes entre elles quand c'est utile (même référence de \
commerce "commerce_ref" = même commerce), sans extrapoler au-delà des faits.

FORMAT DE LA RÉPONSE
{{
  "analyses": [
    {{"ref": "<référence de la demande, ex. D1>", ...champs ci-dessous...}}
  ],
  "synthese": "<vue d'ensemble en 2 phrases maximum>",
  "recommandations_globales": ["<action pour l'ensemble>", ...]   // 0 à 4
}}
Chaque élément de "analyses" contient "ref" et :
{FORMAT_EVALUATION}
Fournis exactement un élément par demande, avec la "ref" fournie."""


def construire(demandes):
    return ("Voici les demandes à analyser.\n"
            + encadrer(json.dumps({"demandes": demandes}, ensure_ascii=False, indent=1, sort_keys=True)))
