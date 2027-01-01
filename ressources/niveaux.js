// Niveaux d'urgence (mêmes valeurs que l'énumération « Urgence » du diagramme de classes)
// et petits outils partagés par les pages Alertes, Incohérences et Seuils.
// Couleurs : uniquement celles du thème terracotta défini dans index.css.

export const ORDRE = ["CRITIQUE", "ELEVEE", "MOYENNE", "FAIBLE"];

export const NIVEAUX = {
  CRITIQUE: { label: "Critique", badge: "bg-rose-100 text-rose-700", barre: "bg-rose-500", point: "bg-rose-500" },
  ELEVEE: { label: "Élevée", badge: "bg-emerald-100 text-emerald-700", barre: "bg-emerald-500", point: "bg-emerald-500" },
  MOYENNE: { label: "Moyenne", badge: "bg-amber-100 text-amber-700", barre: "bg-amber-400", point: "bg-amber-400" },
  FAIBLE: { label: "Faible", badge: "bg-sky-100 text-sky-700", barre: "bg-sky-700", point: "bg-sky-700" },
};

export const fmtNombre = (n) => Number(n).toLocaleString("fr-FR", { maximumFractionDigits: 2 });

// « Huile  Végétale » et « huile végétale » désignent le même type de ressource
export const normaliser = (t) => String(t).trim().replace(/\s+/g, " ").toLowerCase();