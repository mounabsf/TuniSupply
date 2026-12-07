import { useCallback, useEffect, useState } from "react";
import { Check, Download, RefreshCw } from "lucide-react";
import { api } from "../api.js";
import { NIVEAUX, ORDRE, fmtNombre } from "../niveaux.js";
import { telechargerCsv } from "../exportCsv.js";

const MAX_LOTS_AFFICHES = 8;

// Libellés de la comparaison chiffrée, selon la règle qui a détecté l'incohérence
const COMPARAISONS = {
  DEPASSEMENT_CAPACITE: ["Volume enregistré", "Capacité"],
  QUANTITE_ABERRANTE: ["Volume du lot", "Médiane des autres lots"],
  VOLUME_NON_UTILISABLE: ["Périmé ou non conforme", "Volume total enregistré"],
};

// Barre : valeur constatée (plein) comparée à la référence (trait noir)
function Comparateur({ incoherence }) {
  const libelles = COMPARAISONS[incoherence.code];
  if (!libelles || incoherence.reference === null) return null;

  const { valeur, reference } = incoherence;
  const max = Math.max(valeur, reference, 1);
  const couleur = NIVEAUX[incoherence.niveau].barre;

  return (
    <div className="mt-4">
      <div className="relative h-3 rounded-full bg-slate-200">
        <div className={`absolute inset-y-0 left-0 rounded-full ${couleur}`} style={{ width: `${(valeur / max) * 100}%` }} />
        <div className="absolute -bottom-1 -top-1 w-0.5 rounded bg-slate-800" style={{ left: `${Math.min(99.5, (reference / max) * 100)}%` }} />
      </div>
      <div className="mt-2 flex flex-wrap justify-between gap-2 text-xs font-semibold text-slate-500">
        <span>{libelles[0]} · <strong className="text-slate-800">{fmtNombre(valeur)}</strong></span>
        <span>{libelles[1]} · <strong className="text-slate-800">{fmtNombre(reference)}</strong></span>
      </div>
    </div>
  );
}

export default function IncoherencesVolume() {
  const [data, setData] = useState(null);
  const [erreur, setErreur] = useState("");
  const [regle, setRegle] = useState("");
  const [majA, setMajA] = useState(null);

  const charger = useCallback(
    () =>
      api
        .get("/ressources/incoherences/")
        .then((d) => {
          setData(d);
          setMajA(new Date());
          setErreur("");
        })
        .catch(() => setErreur("Impossible de charger l'analyse.")),
    []
  );

  // Contrôle en temps réel : rechargement automatique toutes les 10 secondes
  useEffect(() => {
    charger();
    const minuteur = setInterval(charger, 10000);
    return () => clearInterval(minuteur);
  }, [charger]);

  const compteur = (code) => (data ? data.incoherences.filter((i) => i.code === code).length : 0);
  const liste = data ? data.incoherences.filter((i) => !regle || i.code === regle) : [];

  // Exporte les incohérences affichées (le filtre par contrôle est respecté)
  const exporter = () =>
    telechargerCsv(
      "incoherences-volume",
      [
        ["Contrôle", (i) => i.titre],
        ["Niveau", (i) => i.niveau_label],
        ["Centre", (i) => i.centre_nom],
        ["Valeur constatée", (i) => i.valeur],
        ["Référence", (i) => i.reference],
        ["Lots concernés", (i) => i.lots.join(" | ")],
        ["Message", (i) => i.message],
      ],
      liste
    );

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Incohérences de <em>volume</em></h1>
          <p className="text-slate-500">Contrôle automatique des volumes enregistrés dans les stocks de gros.</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button onClick={charger} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50">
            <RefreshCw size={14} /> Actualiser
          </button>
          <button
            onClick={exporter}
            disabled={!data || liste.length === 0}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <Download size={14} /> Exporter en CSV
          </button>
        </div>
      </div>

      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {!data && !erreur && <p className="mt-10 text-center text-slate-400">Chargement…</p>}

      {data && (
        <>
          {/* ===== Résumé par niveau ===== */}
          <div className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
            {ORDRE.map((niveau) => {
              const n = NIVEAUX[niveau];
              return (
                <div key={niveau} className="card p-5">
                  <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    <span className={`h-2.5 w-2.5 rounded-full ${n.point}`} /> {n.label}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-bold text-slate-800">{data.resume[niveau]}</p>
                  <p className="text-xs text-slate-400">incohérence{data.resume[niveau] > 1 ? "s" : ""}</p>
                </div>
              );
            })}
          </div>

          {majA && (
            <p className="mt-3 flex items-center gap-2 text-xs text-slate-400">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
              {data.nb_lots_analyses} lot{data.nb_lots_analyses > 1 ? "s" : ""} analysé{data.nb_lots_analyses > 1 ? "s" : ""} dans {data.nb_centres_analyses} centre{data.nb_centres_analyses > 1 ? "s" : ""}
              · mise à jour automatique · dernière actualisation à {majA.toLocaleTimeString("fr-FR")}
            </p>
          )}

          {/* ===== Filtre par règle de contrôle ===== */}
          <div className="mt-6 flex flex-wrap gap-2">
            <button
              onClick={() => setRegle("")}
              className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                regle === "" ? "bg-emerald-600 text-white" : "bg-white text-slate-500 hover:bg-emerald-50"
              }`}
            >
              Toutes ({data.resume.total})
            </button>
            {data.regles.map((r) => (
              <button
                key={r.code}
                onClick={() => setRegle(regle === r.code ? "" : r.code)}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold transition ${
                  regle === r.code ? "bg-emerald-600 text-white" : "bg-white text-slate-500 hover:bg-emerald-50"
                }`}
              >
                {r.titre} ({compteur(r.code)})
              </button>
            ))}
          </div>

          {/* ===== Liste des incohérences ===== */}
          <div className="mt-5 space-y-5">
            {data.incoherences.length === 0 ? (
              <div className="card flex items-center gap-4 p-8">
                <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-emerald-100 text-emerald-700">
                  <Check size={24} />
                </span>
                <div>
                  <p className="text-lg font-bold text-slate-800">Aucune incohérence détectée</p>
                  <p className="text-slate-500">Les volumes enregistrés passent tous les contrôles.</p>
                </div>
              </div>
            ) : liste.length === 0 ? (
              <p className="p-10 text-center text-slate-400">Aucune incohérence pour ce contrôle.</p>
            ) : (
              liste.map((i, index) => {
                const n = NIVEAUX[i.niveau];
                return (
                  <article key={`${i.code}-${index}`} className="card relative overflow-hidden p-6 pl-8">
                    <span className={`absolute inset-y-0 left-0 w-2 ${n.barre}`} />

                    <div className="flex flex-wrap items-center gap-2">
                      <span className={`rounded-full px-3 py-1 text-xs font-bold ${n.badge}`}>{n.label}</span>
                      <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">{i.titre}</span>
                      <span className="text-sm font-semibold text-slate-500">{i.centre_nom}</span>
                    </div>

                    <p className="mt-3 text-slate-700">{i.message}</p>

                    <Comparateur incoherence={i} />

                    {i.lots.length > 0 && (
                      <div className="mt-4 flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Lots concernés</span>
                        {i.lots.slice(0, MAX_LOTS_AFFICHES).map((id) => (
                          <span key={id} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-700">{id}</span>
                        ))}
                        {i.lots.length > MAX_LOTS_AFFICHES && (
                          <span className="text-xs font-semibold text-slate-400">+ {i.lots.length - MAX_LOTS_AFFICHES} autres</span>
                        )}
                      </div>
                    )}
                  </article>
                );
              })
            )}
          </div>

          {/* ===== Méthode de contrôle : transparente, sans IA ===== */}
          <details className="card mt-8 p-6">
            <summary className="cursor-pointer text-lg font-bold text-slate-800">Comment les incohérences sont-elles détectées ?</summary>
            <p className="mt-3 text-sm text-slate-500">
              Quatre contrôles à règles chiffrées et vérifiables, pas de modèle d'intelligence artificielle.
            </p>
            <ul className="mt-4 space-y-3">
              {data.regles.map((r) => (
                <li key={r.code} className="rounded-2xl bg-slate-50 p-4">
                  <p className="font-bold text-slate-800">{r.titre}</p>
                  <p className="mt-1 text-sm text-slate-600">{r.description}</p>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </div>
  );
}