export const COULEURS = ["#16a34a", "#2563eb", "#dc2626", "#9333ea", "#ea580c", "#0891b2", "#ca8a04"];
export const COULEUR_ISOLE = "#94a3b8";

/* Couleur d'un groupe : suit son numéro (1, 2, 3...), identique partout dans l'application */
export const couleurGroupe = (g) =>
  g.isole || !g.numero ? COULEUR_ISOLE : COULEURS[(g.numero - 1) % COULEURS.length];
