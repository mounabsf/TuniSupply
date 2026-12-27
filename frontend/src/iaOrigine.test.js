import assert from "node:assert/strict";
import { test } from "node:test";
import { bilanAnalyse, origineLigne, texteSynthese } from "./iaOrigine.js";

const base = { ia_disponible: true, erreur: null, nb_demandes: 8, nb_analysees: 8, nb_depuis_cache: 0,
  nb_nouvelles: 8, appel_gemini: true, partiel: false, synthese: "Synthèse." };

test("analyse Gemini réussie", () => {
  const b = bilanAnalyse(base);
  assert.equal(b.type, "succes");
  assert.match(b.texte, /8 nouvelle\(s\) analyse\(s\) Gemini/);
});

test("résultats venant uniquement de la mémoire : aucun appel annoncé", () => {
  const b = bilanAnalyse({ ...base, nb_depuis_cache: 8, nb_nouvelles: 0, appel_gemini: false, synthese: "" });
  assert.equal(b.type, "cache");
  assert.match(b.texte, /Aucun appel à Gemini/);
});

test("erreur Gemini : jamais présentée comme un succès", () => {
  const b = bilanAnalyse({ ...base, ia_disponible: false, erreur: { code: "SERVICE", message: "Service indisponible." } });
  assert.equal(b.type, "erreur");
  assert.equal(b.texte, "Service indisponible.");
});

test("lot partiel signalé", () => {
  const b = bilanAnalyse({ ...base, nb_analysees: 6, nb_nouvelles: 6, partiel: true });
  assert.equal(b.type, "partiel");
  assert.match(b.texte, /2 demande\(s\)/);
});

test("origine de chaque ligne", () => {
  assert.equal(origineLigne({ demande_id: 1, analyse: null }), "REGLES");
  assert.equal(origineLigne({ demande_id: 1, analyse: { id: 5 } }), "CACHE");
  assert.equal(origineLigne({ demande_id: 1, analyse: { id: 5 } }, { 1: "GEMINI" }), "GEMINI");
  assert.equal(origineLigne({ demande_id: 2, analyse: null }, { 2: "REGLES" }), "REGLES");
  // ancienne analyse encore affichée après un échec : jamais « règles »
  assert.equal(origineLigne({ demande_id: 3, analyse: { id: 9 } }, { 3: "REGLES" }), "CACHE");
  // données modifiées depuis l'analyse : étiquetée périmée, même si le serveur a répondu CACHE
  assert.equal(origineLigne({ demande_id: 4, analyse: { id: 9, a_jour: false } }, { 4: "CACHE" }), "PERIMEE");
});

test("synthèse : jamais fabriquée", () => {
  assert.equal(texteSynthese(base), "Synthèse.");
  assert.match(texteSynthese({ ...base, synthese: "" }), /n'a pas fourni de synthèse/);
  assert.match(texteSynthese({ ...base, synthese: "", appel_gemini: false }), /Aucune synthèse globale/);
  assert.equal(texteSynthese({ ...base, ia_disponible: false }), null);
});
