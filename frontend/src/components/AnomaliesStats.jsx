import { ArrowRight, CalendarDays, MapPinned, ShieldQuestion, Siren } from "lucide-react";
import { Nombre } from "./charts.jsx";
import { COULEURS } from "../couleurs.js";

// Courbe des 14 derniers jours (SVG) : montre la tendance d'un coup d'œil.
export function Courbe({ points, couleur }) {
  if (!points?.length) return null;
  const max = Math.max(...points.map((p) => p.n), 1);
  const L = 120, H = 34;
  const xy = points.map((p, i) => [(i / (points.length - 1)) * L, H - 3 - (p.n / max) * (H - 8)]);
  const ligne = xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [dx, dy] = xy[xy.length - 1];
  return (
    <svg viewBox={`0 0 ${L} ${H}`} className="mt-2 h-8 w-full" aria-hidden="true" preserveAspectRatio="none">
      <polyline points={`0,${H} ${ligne} ${L},${H}`} fill={couleur} opacity="0.12" />
      <polyline points={ligne} fill="none" stroke={couleur} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      <circle cx={dx} cy={dy} r="2.6" fill={couleur} />
    </svg>
  );
}

export function Kpi({ titre, valeur, detail, couleur, Icone, onClick, actif, indice, children }) {
  const Balise = onClick ? "button" : "div";
  return (
    <Balise onClick={onClick} style={{ animationDelay: `${indice * 70}ms` }}
      className={`anim-fade-up group relative overflow-hidden rounded-2xl bg-white p-5 text-left shadow-md shadow-slate-200/60 transition duration-300 ${
        onClick ? "cursor-pointer hover:-translate-y-1 hover:shadow-xl" : ""} ${actif ? "ring-2 ring-teal-600" : ""}`}>
      <span className="absolute -right-5 -top-5 grid h-20 w-20 place-items-center rounded-full opacity-10 transition duration-500 group-hover:scale-125" style={{ background: couleur }} />
      <Icone size={18} className="absolute right-4 top-4" style={{ color: couleur }} />
      <p className="text-3xl font-extrabold" style={{ color: couleur }}><Nombre valeur={valeur} /></p>
      <p className="text-sm font-semibold text-slate-600">{titre}</p>
      <p className="flex items-center gap-1 text-xs text-slate-400">
        {detail}
        {onClick && <ArrowRight size={12} className="opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100" />}
      </p>
      {children}
    </Balise>
  );
}

// Les 4 indicateurs (KPI). `d` = réponse de /signalements/stats/ ; certains KPI sont cliquables (filtres rapides).
export default function AnomaliesStats({ d, semaineActive, onSemaine, onTous }) {
  if (!d) return <div className="mt-6 h-28 animate-pulse rounded-2xl bg-slate-100" />;
  return (
    <section className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <Kpi indice={0} Icone={Siren} titre="Signalements" valeur={d.total} detail="afficher tout" couleur={COULEURS.terracotta} onClick={onTous} />
      <Kpi indice={1} Icone={CalendarDays} titre="Cette semaine" valeur={d.sept_jours} detail="filtrer les 7 derniers jours"
        couleur={COULEURS.brique} onClick={onSemaine} actif={semaineActive}>
        <Courbe points={d.evolution} couleur={COULEURS.brique} />
      </Kpi>
      <Kpi indice={2} Icone={MapPinned} titre="Zones touchées" valeur={d.zones_touchees} detail="au moins un signalement" couleur={COULEURS.olive} />
      <Kpi indice={3} Icone={ShieldQuestion} titre="Sans commerce" valeur={d.sans_commerce} detail="aucune zone associée" couleur={COULEURS.chocolat} />
    </section>
  );
}
