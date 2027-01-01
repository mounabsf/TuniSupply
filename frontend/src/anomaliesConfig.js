// Constantes partagées par les pages du module « Anomalies & alertes »

// Fonctionnalité « Anomalies liées » (interrupteur : mettre false pour la désactiver, p. ex. hors sprint).
// false = désactivée partout (lien grisé, menu grisé, adresse redirigée). true = active.
export const LIEES_ACTIVE = true;

// Page « Alertes prioritaires » (même principe que ci-dessus).
export const ALERTES_ACTIVE = true;

export const TYPES = [
  ["", "Tous"],
  ["PRIX_ABUSIF", "Prix abusif"],
  ["STOCKAGE_EXCESSIF", "Stockage excessif"],
  ["PRODUIT_PERIME", "Produit périmé"],
  ["AUTRE", "Autre"],
];

export const TYPE_BADGES = {
  PRIX_ABUSIF: "bg-rose-100 text-rose-700",
  STOCKAGE_EXCESSIF: "bg-sky-100 text-sky-700",
  PRODUIT_PERIME: "bg-amber-100 text-amber-700",
  AUTRE: "bg-slate-200 text-slate-600",
};

// Suivi du traitement d'un signalement (codes = ceux de l'API)
export const STATUTS = [
  ["NOUVEAU", "Nouveau"],
  ["EN_COURS", "En cours"],
  ["RESOLU", "Résolu"],
  ["REJETE", "Rejeté"],
];

export const STATUT_BADGES = {
  NOUVEAU: "bg-sky-100 text-sky-700",
  EN_COURS: "bg-amber-100 text-amber-700",
  RESOLU: "bg-emerald-100 text-emerald-700",
  REJETE: "bg-slate-200 text-slate-600",
};

// Couleur de chaque statut dans les barres d'avancement
export const STATUT_BARRES = {
  NOUVEAU: "bg-sky-400", EN_COURS: "bg-amber-400", RESOLU: "bg-emerald-500", REJETE: "bg-slate-300",
};

// Teintes fixes des statuts (le thème remappe les verts / bleus de Tailwind) : barres, anneaux, jauges
export const STATUT_COULEURS = { NOUVEAU: "#3f7f93", EN_COURS: "#e8b44a", RESOLU: "#5f6a26", REJETE: "#b9ad94" };

// Liseré coloré à gauche d'une ligne de la liste
export const STATUT_BORDURES = {
  NOUVEAU: "border-l-sky-400", EN_COURS: "border-l-amber-400", RESOLU: "border-l-emerald-500", REJETE: "border-l-slate-300",
};

// Force d'un lien entre deux anomalies (voir anomalies/services.py : analyser_liens)
export const FORCES = {
  FORTE: ["Lien fort", "bg-rose-100 text-rose-700"],
  MOYENNE: ["Lien moyen", "bg-amber-100 text-amber-700"],
  FAIBLE: ["Lien faible", "bg-slate-200 text-slate-600"],
};

export const MOTIF_BADGES = {
  alerte: "bg-rose-50 text-rose-700", commerce: "bg-orange-50 text-orange-700", zone: "bg-amber-50 text-amber-700",
  doublon: "bg-violet-100 text-violet-700", type: "bg-sky-50 text-sky-700", periode: "bg-emerald-50 text-emerald-700",
  inspecteur: "bg-slate-100 text-slate-600",
};

// Tris proposés dans la liste (valeur envoyée dans ?tri=)
export const TRIS = [
  ["-date", "Plus récents d'abord"],
  ["date", "Plus anciens d'abord"],
  ["type", "Type (A → Z)"],
  ["statut", "Statut"],
  ["commerce", "Commerce (A → Z)"],
  ["zone", "Zone (A → Z)"],
];

export const TAILLES_PAGE = [10, 20, 50];

export const URGENCES = [
  ["CRITIQUE", "Critique"],
  ["ELEVEE", "Élevée"],
  ["MOYENNE", "Moyenne"],
  ["FAIBLE", "Faible"],
];

export const URGENCE_BADGES = {
  CRITIQUE: "bg-rose-100 text-rose-700",
  ELEVEE: "bg-orange-100 text-orange-700",
  MOYENNE: "bg-amber-100 text-amber-700",
  FAIBLE: "bg-sky-100 text-sky-700",
};

export const formatDate = (iso) =>
  new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });
