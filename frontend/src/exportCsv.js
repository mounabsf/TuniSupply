// Export CSV prêt pour Excel en français : séparateur « ; », virgule décimale, accents conservés (BOM UTF-8).

const cellule = (v) => {
    const texte = v === null || v === undefined ? "" : typeof v === "number" ? String(v).replace(".", ",") : String(v);
    return /[;"\n\r]/.test(texte) ? `"${texte.replace(/"/g, '""')}"` : texte;
  };
  
  // colonnes : [[« Titre de colonne », (ligne) => valeur], ...]
  export function telechargerCsv(prefixeNom, colonnes, lignes) {
    const entete = colonnes.map(([titre]) => cellule(titre)).join(";");
    const corps = lignes.map((l) => colonnes.map(([, lire]) => cellule(lire(l))).join(";"));
    const contenu = "﻿" + [entete, ...corps].join("\r\n");
  
    const jour = new Date().toISOString().slice(0, 10);
    const lien = document.createElement("a");
    lien.href = URL.createObjectURL(new Blob([contenu], { type: "text/csv;charset=utf-8" }));
    lien.download = `${prefixeNom}-${jour}.csv`;
    document.body.appendChild(lien);
    lien.click();
    lien.remove();
    URL.revokeObjectURL(lien.href);
  }