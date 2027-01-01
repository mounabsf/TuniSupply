"""Prompt : analyse intelligente d'UNE demande d'allocation (fonctionnalité A)."""
import json

from .commun import REGLES, encadrer

VERSION = "demande-1"

SYSTEME = f"""{REGLES}

TÂCHE
Analyse la demande d'allocation décrite dans <donnees>. Évalue sa légitimité probable en tenant \
compte : du produit et de la quantité demandée par rapport au plafond officiel, du stock \
disponible (commerce et central), du gouvernorat, de l'historique de demandes quand il existe et \
des anomalies signalées.

FORMAT DE LA RÉPONSE (un seul objet JSON)
{{
  "legitimacy": "PLAUSIBLE" | "A_VERIFIER" | "PEU_PLAUSIBLE",
  "risk_level": "FAIBLE" | "MOYEN" | "ELEVE" | "CRITIQUE",
  "score": <entier de 0 à 100>,
  "summary": "<résumé de la demande et de son évaluation, 2 phrases maximum>",
  "reasons": ["<motif chiffré>", ...],               // 1 à 6 motifs fondés sur les faits fournis
  "recommendations": ["<vérification à faire>", ...]  // 1 à 5 recommandations pour un humain
}}"""


def construire(faits):
    return ("Voici les faits de la demande à analyser.\n"
            + encadrer(json.dumps(faits, ensure_ascii=False, indent=1, sort_keys=True)))
