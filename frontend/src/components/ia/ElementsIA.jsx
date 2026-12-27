import { AlertTriangle, Info, Loader2, Sparkles } from "lucide-react";
import { GRAVITES, LEGITIMITES, MENTION_INDICATIVE, NIVEAUX_IA, fmtDate, fmtNb } from "../../iaConfig.js";

export function BadgeRisque({ niveau, titre }) {
  const n = NIVEAUX_IA[niveau];
  if (!n) return <span className="text-xs text-slate-400">—</span>;
  return (
    <span title={titre} className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-bold ${n.badge}`}>
      Risque {n.label.toLowerCase()}
    </span>
  );
}

export function BadgeLegitimite({ valeur }) {
  const l = LEGITIMITES[valeur];
  if (!l) return null;
  return <span className={`inline-flex rounded-full px-2.5 py-1 text-xs font-bold ${l.badge}`}>Légitimité : {l.label}</span>;
}

export function BarreScore({ score, niveau }) {
  const n = NIVEAUX_IA[niveau];
  return (
    <div className="flex items-center gap-2" title="Score indicatif sur 100">
      <div className="h-2 w-24 rounded-full bg-slate-100">
        <div className={`h-full rounded-full ${n?.barre || "bg-slate-300"}`} style={{ width: `${Math.min(100, score ?? 0)}%` }} />
      </div>
      <span className="text-xs font-bold text-slate-600">{score ?? "—"}/100</span>
    </div>
  );
}

// Toutes les pages d'analyse : le résultat est une aide, jamais une décision.
export function MentionIndicative() {
  return (
    <p className="flex items-start gap-2 rounded-2xl bg-slate-50 p-3 text-xs text-slate-500">
      <Info size={14} className="mt-0.5 shrink-0" /> {MENTION_INDICATIVE}
    </p>
  );
}

export function Chargement({ texte = "Chargement…" }) {
  return (
    <div className="flex items-center justify-center gap-2 rounded-[2rem] bg-white p-10 text-sm text-slate-400 shadow-sm ring-1 ring-black/5" role="status">
      <Loader2 size={18} className="animate-spin" /> {texte}
    </div>
  );
}

export function EtatVide({ titre, texte }) {
  return (
    <div className="rounded-[2rem] bg-white p-10 text-center shadow-sm ring-1 ring-black/5">
      <p className="font-bold text-slate-700">{titre}</p>
      {texte && <p className="mt-1 text-sm text-slate-500">{texte}</p>}
    </div>
  );
}

export function MessageErreur({ texte, onRetry }) {
  if (!texte) return null;
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">
      <span>{texte}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="rounded-xl bg-white px-3 py-1.5 text-xs font-bold text-rose-600 ring-1 ring-rose-200 hover:bg-rose-100">
          Réessayer
        </button>
      )}
    </div>
  );
}

// Explique l'état de l'IA : non configurée, indisponible (quota, réseau…) ou prête.
export function BandeauIA({ ia, erreur }) {
  if (ia && !ia.configuree) {
    return (
      <p role="status" className="flex items-start gap-2 rounded-2xl bg-amber-50 p-3 text-sm text-amber-800">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" />
        L'analyse IA n'est pas configurée sur le serveur (clé Gemini absente du fichier .env). Les indicateurs chiffrés restent disponibles.
      </p>
    );
  }
  if (erreur) {
    return (
      <p role="alert" className="flex items-start gap-2 rounded-2xl bg-amber-50 p-3 text-sm text-amber-800">
        <AlertTriangle size={16} className="mt-0.5 shrink-0" />
        Analyse IA indisponible : {erreur.message} Les indicateurs chiffrés ci-dessous restent valides.
      </p>
    );
  }
  return null;
}

export function Liste({ titre, elements, icone: Icone = Sparkles }) {
  if (!elements?.length) return null;
  return (
    <div>
      <p className="text-xs font-bold uppercase tracking-wide text-slate-400">{titre}</p>
      <ul className="mt-2 space-y-1.5">
        {elements.map((e) => (
          <li key={e} className="flex items-start gap-2 text-sm text-slate-700">
            <Icone size={14} className="mt-1 shrink-0 text-[#75452f]" /> {e}
          </li>
        ))}
      </ul>
    </div>
  );
}

// Résultat d'une analyse Gemini (résumé, motifs, recommandations) — version enregistrée.
export function BlocAnalyse({ analyse }) {
  if (!analyse) return null;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <BadgeRisque niveau={analyse.niveau} />
        <BadgeLegitimite valeur={analyse.legitimite} />
        <BarreScore score={analyse.score} niveau={analyse.niveau} />
        {analyse.releve_par_regles && (
          <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-500" title="Les règles chiffrées ont imposé un niveau plus élevé que celui proposé par l'IA.">
            Niveau relevé par les règles
          </span>
        )}
      </div>
      {analyse.resume && <p className="text-sm leading-relaxed text-slate-700">{analyse.resume}</p>}
      <Liste titre="Justifications" elements={analyse.motifs} icone={AlertTriangle} />
      <Liste titre="Recommandations" elements={analyse.recommandations} />
      <p className="text-xs text-slate-400">
        Analysé le {fmtDate(analyse.cree_le)} · modèle {analyse.modele}
        {analyse.cree_par ? ` · par ${analyse.cree_par}` : ""}
      </p>
      {analyse.a_jour === false && (
        <p className="rounded-xl bg-amber-50 p-2.5 text-xs text-amber-800">
          Les données ont changé depuis cette analyse : relancez-la pour obtenir un résultat à jour.
        </p>
      )}
    </div>
  );
}

export function ListeSignaux({ signaux }) {
  if (!signaux?.length) return <p className="text-sm text-slate-400">Aucun signal détecté par les règles.</p>;
  return (
    <ul className="space-y-2">
      {signaux.map((s, i) => (
        <li key={`${s.code}-${i}`} className="rounded-xl bg-slate-50 p-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${GRAVITES[s.gravite] || GRAVITES.INFO}`}>{s.gravite}</span>
            <span className="font-semibold text-slate-700">{s.libelle}</span>
            {s.produit && <span className="text-xs text-slate-400">· {s.produit}</span>}
            <span className="ml-auto text-xs font-bold text-slate-400">+{s.points} pts</span>
          </div>
          <p className="mt-1 text-xs text-slate-500">{s.detail}</p>
          {(s.valeur_observee != null || s.valeur_reference != null) && (
            <p className="mt-1 text-xs text-slate-400">
              Valeur observée : <b>{s.valeur_observee != null ? fmtNb(s.valeur_observee) : "—"}</b>
              {" · "}référence : <b>{s.valeur_reference != null ? fmtNb(s.valeur_reference) : "—"}</b>
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

export function Carte({ titre, droite, children }) {
  return (
    <section className="rounded-[2rem] bg-white p-5 shadow-sm ring-1 ring-black/5 sm:p-6">
      {(titre || droite) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {titre && <h2 className="text-lg font-extrabold text-slate-800">{titre}</h2>}
          {droite}
        </div>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, valeur, note }) {
  return (
    <div className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-black/5">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
      <p className="mt-1 text-3xl font-extrabold text-[#75452f]">{valeur}</p>
      {note && <p className="mt-0.5 text-xs text-slate-400">{note}</p>}
    </div>
  );
}

export const classeChamp =
  "rounded-xl border border-black/5 bg-white px-3 py-2 text-sm outline-none focus:ring-4 focus:ring-amber-100";

export const classeBouton =
  "inline-flex items-center gap-2 rounded-xl bg-[#75452f] px-4 py-2.5 text-sm font-bold text-white transition hover:bg-[#603822] disabled:opacity-50";

export const classeBoutonSecondaire =
  "inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-bold text-[#75452f] ring-1 ring-black/10 transition hover:bg-amber-50 disabled:opacity-50";

// Filtres communs (produit, région, niveau…) ; chaque champ n'est affiché que s'il est fourni.
export function Filtres({ valeurs, onChange, filtres, avec = ["produit", "gouvernorat", "niveau"], extra }) {
  const maj = (cle) => (e) => onChange({ ...valeurs, [cle]: e.target.value });
  return (
    <div className="flex flex-wrap items-end gap-3">
      {extra}
      {avec.includes("produit") && (
        <label className="text-xs font-semibold text-slate-600">
          Produit
          <select className={`${classeChamp} mt-1 block`} value={valeurs.produit} onChange={maj("produit")}>
            <option value="">Tous</option>
            {(filtres?.produits || []).map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
          </select>
        </label>
      )}
      {avec.includes("gouvernorat") && (
        <label className="text-xs font-semibold text-slate-600">
          Gouvernorat
          <select className={`${classeChamp} mt-1 block`} value={valeurs.gouvernorat} onChange={maj("gouvernorat")}>
            <option value="">Tous</option>
            {(filtres?.gouvernorats || []).map((g) => <option key={g} value={g}>{g}</option>)}
          </select>
        </label>
      )}
      {avec.includes("niveau") && (
        <label className="text-xs font-semibold text-slate-600">
          Niveau de risque
          <select className={`${classeChamp} mt-1 block`} value={valeurs.niveau} onChange={maj("niveau")}>
            <option value="">Tous</option>
            <option value="CRITIQUE">Critique</option>
            <option value="ELEVE">Élevé</option>
            <option value="MOYEN">Moyen</option>
            <option value="FAIBLE">Faible</option>
          </select>
        </label>
      )}
    </div>
  );
}
