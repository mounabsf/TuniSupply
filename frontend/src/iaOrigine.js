// Origine d'un résultat d'analyse et bilan d'une analyse lancée : fonctions pures (testées avec
// `node --test src/iaOrigine.test.js`). Règle d'or : un résultat issu des seules règles métier
// n'est JAMAIS présenté comme une analyse Gemini.

export const ORIGINES = {
  GEMINI: { label: "Gemini · nouvelle analyse", badge: "bg-teal-100 text-teal-700" },
  CACHE: { label: "Gemini · mémoire (aucun appel)", badge: "bg-sky-100 text-sky-700" },
  PERIMEE: { label: "Ancienne analyse (données modifiées)", badge: "bg-amber-100 text-amber-800" },
  REGLES: { label: "Règles métier uniquement", badge: "bg-slate-100 text-slate-600" },
};

// `origines` : { [demande_id]: "GEMINI" | "CACHE" | "REGLES" } issu de la dernière analyse lancée.
// Sans analyse lancée, une analyse déjà enregistrée vient de la mémoire ; sinon des règles.
export function origineLigne(ligne, origines = {}) {
  const connue = origines[ligne.demande_id];
  if (ligne.analyse?.a_jour === false) return "PERIMEE";   // jamais présentée comme une analyse actuelle
  // une analyse Gemini affichée vient forcément de Gemini : jamais l'étiquette « règles »
  if (connue && ORIGINES[connue] && !(connue === "REGLES" && ligne.analyse)) return connue;
  return ligne.analyse ? "CACHE" : "REGLES";
}

// Résume le résultat d'un POST d'analyse en un message non bloquant pour la page.
export function bilanAnalyse(r) {
  if (!r) return null;
  if (!r.ia_disponible) {
    return { type: "erreur", titre: "L'analyse Gemini a échoué", texte: r.erreur?.message || "Gemini est indisponible." };
  }
  if (r.message && r.nb_demandes === 0) return { type: "info", titre: "Rien à analyser", texte: r.message };
  const nouvelles = r.nb_nouvelles ?? 0;
  const cache = r.nb_depuis_cache ?? 0;
  const parties = [];
  if (nouvelles) parties.push(`${nouvelles} nouvelle(s) analyse(s) Gemini`);
  if (cache) parties.push(`${cache} résultat(s) récupéré(s) de la mémoire`);
  const detail = parties.join(" · ");
  if (!r.appel_gemini) {
    return { type: "cache", titre: "Résultats récupérés de la mémoire", texte: `${detail}. Aucun appel à Gemini n'a été fait ; utilisez « Relancer sans mémoire » pour en forcer un.` };
  }
  if (r.partiel) {
    return { type: "partiel", titre: "Analyse partielle", texte: `${detail}. Gemini n'a pas traité ${r.nb_demandes - r.nb_analysees} demande(s) : elles restent affichées avec les règles métier uniquement.` };
  }
  return { type: "succes", titre: "Analyse Gemini terminée", texte: detail };
}

// Texte à afficher à la place d'une synthèse absente (jamais de synthèse inventée).
export function texteSynthese(r) {
  if (!r?.ia_disponible) return null;
  if (r.synthese) return r.synthese;
  if (!r.appel_gemini) return "Aucune synthèse globale n'avait été fournie par Gemini pour ce lot lors de l'analyse enregistrée.";
  return "Gemini n'a pas fourni de synthèse globale pour cette analyse.";
}
