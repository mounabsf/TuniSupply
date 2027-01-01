import { useEffect, useState } from "react";
import { api } from "../api.js";
import { STATUTS, STATUT_BADGES, STATUT_COULEURS } from "../anomaliesConfig.js";

// Anneau animé (pourcentage au centre).
export function Anneau({ pourcent, libelle, couleur = "#5f6a26", taille = 96 }) {
  const R = 34, C = 2 * Math.PI * R;
  const [v, setV] = useState(0);
  useEffect(() => { const t = setTimeout(() => setV(pourcent), 200); return () => clearTimeout(t); }, [pourcent]);
  return (
    <div className="relative grid shrink-0 place-items-center" style={{ width: taille, height: taille }}>
      <svg viewBox="0 0 84 84" className="absolute inset-0 -rotate-90">
        <circle cx="42" cy="42" r={R} fill="none" stroke="#efe6d4" strokeWidth="9" />
        <circle cx="42" cy="42" r={R} fill="none" stroke={couleur} strokeWidth="9" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C - (C * v) / 100} style={{ transition: "stroke-dashoffset 1.2s cubic-bezier(.2,.7,.2,1)" }} />
      </svg>
      <div className="text-center leading-none">
        <p className="font-extrabold text-teal-600" style={{ fontSize: taille * 0.25 }}>{pourcent}<span className="text-xs">%</span></p>
        {libelle && <p className="mt-1 text-[10px] font-bold uppercase tracking-wide text-slate-400">{libelle}</p>}
      </div>
    </div>
  );
}

// Barre d'avancement : un segment coloré par statut + légende chiffrée.
export function BarreStatuts({ statuts }) {
  const total = Object.values(statuts).reduce((a, b) => a + b, 0) || 1;
  return (
    <div>
      <div className="flex h-2.5 overflow-hidden rounded-full bg-slate-100">
        {STATUTS.map(([code]) => statuts[code] > 0 && (
          <div key={code} className="transition-all duration-700" style={{ width: `${(statuts[code] / total) * 100}%`, background: STATUT_COULEURS[code] }} />
        ))}
      </div>
      <p className="mt-1.5 flex flex-wrap gap-x-3 text-xs text-slate-500">
        {STATUTS.map(([code, label]) => statuts[code] > 0 && (
          <span key={code} className="inline-flex items-center gap-1">
            <span className="h-2 w-2 rounded-full" style={{ background: STATUT_COULEURS[code] }} />{statuts[code]} {label.toLowerCase()}
          </span>
        ))}
      </p>
    </div>
  );
}

// Changer le statut de tout un groupe en un clic (pastilles). Le rejet demande un motif.
export function ActionsGroupe({ ids, onFait, libelle = "Traiter tout le groupe" }) {
  const [rejet, setRejet] = useState(false);
  const [motif, setMotif] = useState("");
  const [msg, setMsg] = useState(null);
  const [occupe, setOccupe] = useState(false);

  const appliquer = async (statut, note = "") => {
    setOccupe(true);
    setMsg(null);
    try {
      const r = await api.post("/signalements/statut-groupe/", { ids, statut, note });
      setRejet(false);
      setMotif("");
      setMsg({ ok: true, texte: r.modifies ? `${r.modifies} signalement(s) passé(s) en « ${STATUTS.find(([c]) => c === statut)[1]} ».` : "Rien à changer : tous ont déjà ce statut." });
      onFait?.();
    } catch (err) {
      setMsg({ ok: false, texte: err.note?.[0] || err.detail || "Action impossible." });
    } finally {
      setOccupe(false);
    }
  };

  return (
    <div className="rounded-2xl bg-slate-50 p-4">
      <p className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-400">{libelle} ({ids.length})</p>
      <div className="flex flex-wrap gap-2">
        {STATUTS.map(([code, label]) => (
          <button key={code} disabled={occupe || ids.length === 0}
            onClick={() => (code === "REJETE" ? setRejet((r) => !r) : appliquer(code))}
            className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition hover:-translate-y-0.5 hover:bg-teal-600 hover:text-white hover:shadow-md disabled:opacity-50 ${STATUT_BADGES[code]}`}>
            {label}
          </button>
        ))}
      </div>
      {rejet && (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); appliquer("REJETE", motif); }}>
          <input autoFocus value={motif} onChange={(e) => setMotif(e.target.value)} maxLength={500} placeholder="Motif du rejet (obligatoire)"
            className="min-w-0 flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10" />
          <button className="rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700">Rejeter</button>
        </form>
      )}
      {msg && <p className={`mt-2 text-sm ${msg.ok ? "text-teal-600" : "text-rose-600"}`}>{msg.texte}</p>}
    </div>
  );
}
