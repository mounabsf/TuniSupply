
const protegerValeur = (valeur) => {
  if (valeur === null || valeur === undefined) return "";

  let texte;

  if (Array.isArray(valeur)) {
    texte = valeur.join(", ");
  } else if (typeof valeur === "object") {
    texte = JSON.stringify(valeur);
  } else {
    texte = String(valeur);
  }

  // Évite qu'Excel interprète une cellule comme une formule.
  if (/^[\s]*[=+\-@]/.test(texte)) {
    texte = `'${texte}`;
  }

  return `"${texte.replaceAll('"', '""')}"`;
};

export function telechargerCsv(lignes, nomFichier = "export.csv") {
  if (!Array.isArray(lignes) || lignes.length === 0) {
    console.warn("Export CSV impossible : aucune donnée à exporter.");
    return false;
  }

  const colonnes = [
    ...new Set(
      lignes
        .filter((ligne) => ligne && typeof ligne === "object")
        .flatMap((ligne) => Object.keys(ligne))
    ),
  ];

  if (colonnes.length === 0) return false;

  const contenu = [
    colonnes.map(protegerValeur).join(";"),
    ...lignes.map((ligne) =>
      colonnes
        .map((colonne) => protegerValeur(ligne?.[colonne]))
        .join(";")
    ),
  ].join("\r\n");

  // BOM UTF-8 : Excel reconnaît correctement les accents.
  const blob = new Blob(["\uFEFF", contenu], {
    type: "text/csv;charset=utf-8;",
  });

  const url = URL.createObjectURL(blob);
  const lien = document.createElement("a");

  const nomSecurise = String(nomFichier)
    .trim()
    .replace(/[<>:"/\\|?*\x00-\x1F]/g, "-");

  lien.href = url;
  lien.download = nomSecurise.toLowerCase().endsWith(".csv")
    ? nomSecurise
    : `${nomSecurise || "export"}.csv`;

  lien.style.display = "none";
  document.body.appendChild(lien);
  lien.click();
  lien.remove();

  window.setTimeout(() => URL.revokeObjectURL(url), 1000);

  return true;
}
