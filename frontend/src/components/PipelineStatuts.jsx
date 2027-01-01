import { useEffect, useState } from "react";
import { STATUTS } from "../anomaliesConfig.js";

// Couleurs propres à la barre (le thème du site remappe les verts / bleus de Tailwind, on fixe donc les teintes)
const COULEUR = { NOUVEAU: "#3f7f93", EN_COURS: "#e8b44a", RESOLU: "#5f6a26", REJETE: "#b9ad94" };
const TEXTE = { NOUVEAU: "text-white", EN_COURS: "text-amber-950", RESOLU: "text-white", REJETE: "text-stone-800" };

// Anneau animé : part des signalements résolus.
function Anneau({ pourcent }) {
  const R = 34, C = 2 * Math.PI * R;
  const [v, setV] = useState(0);
  useEffect(() => { const t = setTimeout(() => setV(pourcent), 200); return () => clearTimeout(t); }, [pourcent]);
  return (
    <div className="relative grid h-24 w-24 shrink-0 place-items-center">
      <svg viewBox="0 0 84 84" className="absolute inset-0 -rotate-90">
        <circle cx="42" cy="42" r={R} fill="none" stroke="#efe6d4" strokeWidth="9" />
        <circle cx="42" cy="42" r={R} fill="none" stroke="#5f6a26" strokeWidth="9" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C - (C * v) / 100} style={{ transition: "stroke-dashoffset 1.2s cubic-bezier(.2,.7,.2,1)" }} />
      </svg>
      <div className="text-center leading-none">
        <p className="text-2xl font-extrabold text-teal-600">{pourcent}<span className="text-sm">%</span></p>
        <p className="mt-1 text-[10px] font-bold uppercase tracking-wide text-slate-400">résolus</p>
      </div>
    </div>
  );
}

// Pipeline de traitement : une barre segmentée cliquable (un segment = un statut, sa largeur = son poids).
export default function PipelineStatuts({ stats, statut, onChoisir }) {
  if (!stats) return <div className="mt-6 h-32 animate-pulse rounded-3xl bg-slate-100" />;
  const par = stats.par_statut || {};
  const total = stats.total || 1;
  const pourcent = Math.round(((par.RESOLU || 0) / total) * 100);

  return (
    <section className="anim-fade-up mt-6 flex flex-wrap items-center gap-6 rounded-3xl bg-white p-5 shadow-md shadow-slate-200/60" style={{ animationDelay: "280ms" }}>
      <Anneau pourcent={pourcent} />
      <div className="min-w-[260px] flex-1">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-sm font-extrabold uppercase tracking-wide text-teal-600">Avancement du traitement</h2>
          {statut && (
            <button onClick={() => onChoisir("")} className="text-xs font-semibold text-slate-400 underline-offset-2 hover:text-teal-600 hover:underline">
              Tout afficher
            </button>
          )}
        </div>
        <div className="flex h-14 gap-1.5">
          {STATUTS.map(([code, label]) => {
            const n = par[code] || 0;
            const actif = statut === code;
            return (
              <button key={code} onClick={() => onChoisir(actif ? "" : code)} title={`${label} : ${n}`}
                style={{ flexGrow: Math.max(n, 3), flexBasis: 0, minWidth: 74, background: COULEUR[code] }}
                className={`${TEXTE[code]} flex flex-col items-start justify-center rounded-xl px-3 text-left transition-all duration-300 hover:-translate-y-0.5 hover:shadow-lg ${
                  statut && !actif ? "opacity-35 saturate-50" : ""} ${actif ? "ring-2 ring-teal-600 ring-offset-2" : ""}`}>
                <span className="text-lg font-extrabold leading-none">{n}</span>
                <span className="text-xs font-semibold opacity-90">{label}</span>
              </button>
            );
          })}
        </div>
        <p className="mt-2 text-xs text-slate-400">Cliquez sur un segment pour filtrer la liste.</p>
      </div>
    </section>
  );
}
