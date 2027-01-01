// Règles communes aux envois de photos de preuve (identiques à celles du serveur)
export const MAX_PHOTOS = 5;
export const MAX_MO = 5;

// Vérifie les fichiers choisis ; retourne { ok: [...], erreur: "..." }
export function verifierFichiers(fichiers, dejaLa = 0) {
  const ok = [];
  let erreur = "";
  for (const f of fichiers) {
    if (!f.type.startsWith("image/")) erreur = `« ${f.name} » n'est pas une image.`;
    else if (f.size > MAX_MO * 1024 * 1024) erreur = `« ${f.name} » dépasse ${MAX_MO} Mo.`;
    else if (dejaLa + ok.length >= MAX_PHOTOS) erreur = `Au plus ${MAX_PHOTOS} photos par signalement.`;
    else ok.push(f);
  }
  return { ok, erreur };
}
