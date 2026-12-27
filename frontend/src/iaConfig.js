// Constantes et petits outils partagés par les pages « Intelligence IA ».
// Les niveaux sont ceux renvoyés par l'API : FAIBLE / MOYEN / ELEVE / CRITIQUE.

export const NIVEAUX_IA = {
  FAIBLE: { label: "Faible", badge: "bg-emerald-100 text-emerald-700", barre: "bg-emerald-500", couleur: "#10b981" },
  MOYEN: { label: "Moyen", badge: "bg-amber-100 text-amber-700", barre: "bg-amber-400", couleur: "#f59e0b" },
  ELEVE: { label: "Élevé", badge: "bg-rose-100 text-rose-700", barre: "bg-rose-500", couleur: "#f43f5e" },
  CRITIQUE: { label: "Critique", badge: "bg-red-700 text-white", barre: "bg-red-700", couleur: "#b91c1c" },
};
// Seuils de score : mêmes valeurs que BORNES_SCORE dans ia/schemas.py (source unique côté Django).
export const ORDRE_NIVEAUX = ["CRITIQUE", "ELEVE", "MOYEN", "FAIBLE"];

export const LEGITIMITES = {
  PLAUSIBLE: { label: "Plausible", badge: "bg-emerald-100 text-emerald-700" },
  A_VERIFIER: { label: "À vérifier", badge: "bg-amber-100 text-amber-700" },
  PEU_PLAUSIBLE: { label: "Peu plausible", badge: "bg-rose-100 text-rose-700" },
};

export const TYPES_ANALYSE = {
  DEMANDE: "Demande",
  COMPORTEMENT: "Comportement",
  PENURIE: "Pénurie",
};

export const GRAVITES = {
  ALERTE: "bg-rose-100 text-rose-700",
  ATTENTION: "bg-amber-100 text-amber-700",
  INFO: "bg-slate-100 text-slate-600",
};

// Types de signalement (anomalies.TypeAnomalie). AUTRE n'est PAS une fraude : simple signalement non catégorisé.
export const TYPES_ANOMALIE = {
  PRIX_ABUSIF: "prix abusif",
  STOCKAGE_EXCESSIF: "stockage excessif",
  PRODUIT_PERIME: "produit périmé",
  AUTRE: "non catégorisé (à vérifier par un humain)",
};

export const STATUTS_DEMANDE = [
  ["EN_ATTENTE", "En attente"],
  ["TOUS", "Tous les statuts"],
];

export const MENTION_INDICATIVE =
  "Résultat indicatif : un comportement suspect n'est pas une fraude. L'IA n'accepte ni ne refuse aucune demande — la décision revient à l'administrateur ou à l'inspecteur.";

export const fmtNb = (n) => (n === null || n === undefined ? "—" : Number(n).toLocaleString("fr-FR", { maximumFractionDigits: 2 }));

export const fmtDate = (iso) => (iso ? new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" }) : "—");

// Message lisible pour une erreur de l'API (jamais de donnée sensible).
export function messageErreur(err) {
  if (err instanceof Error) return "Serveur injoignable. Réessayez dans un instant.";
  if (err?.status === 403) return "Votre rôle ne permet pas d'accéder à cette fonctionnalité.";
  if (err?.status === 404) return "Élément introuvable.";
  if (err?.status === 429) return "Trop d'analyses demandées en peu de temps. Réessayez plus tard.";
  if (typeof err?.detail === "string") return err.detail;
  return "Une erreur est survenue. Réessayez.";
}

// Construit « ?a=1&b=2 » en ignorant les valeurs vides.
export function chaineRequete(params) {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== "" && v !== null && v !== undefined) q.set(k, v);
  });
  const s = q.toString();
  return s ? `?${s}` : "";
}
