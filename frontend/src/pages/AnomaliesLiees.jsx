import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowDown, ArrowRight, ChevronDown, Copy, Layers, Link2, MapPin, Siren, Store, Target,
} from "lucide-react";
import { Kpi } from "../components/AnomaliesStats.jsx";
import { Anneau, ActionsGroupe, BarreStatuts } from "../components/GroupeUi.jsx";
import { api } from "../api.js";
import { MOTIF_BADGES, STATUT_BADGES, TYPE_BADGES, formatDate } from "../anomaliesConfig.js";
import { COULEURS } from "../couleurs.js";

const champ = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10";
const URG = { CRITIQUE: "#c4442b", ELEVEE: "#d2642f", MOYENNE: "#e8b44a", FAIBLE: "#3f7f93" };
const FORCE = { FORTE: ["Lien fort", "#c4442b"], MOYENNE: ["Lien moyen", "#e8b44a"], FAIBLE: ["Lien faible", "#b9ad94"] };
const SCORE_MAX = 12;

// ---------- accueil : les groupes ----------
function LigneSignalement({ s }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-slate-50 px-4 py-3">
      <div className="min-w-0">
        <p className="text-sm font-bold text-slate-700">#{s.id} · {s.commerce_nom || "Commerce non précisé"}</p>
        <p className="truncate text-xs text-slate-400">{formatDate(s.date_signalement)} · {s.description}</p>
      </div>
      <div className="flex items-center gap-2">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${TYPE_BADGES[s.type_anomalie]}`}>{s.type_label}</span>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${STATUT_BADGES[s.statut]}`}>{s.statut_label}</span>
        <Link to={`/anomalies/liees/${s.id}`} className="inline-flex items-center gap-1 text-sm font-semibold text-teal-600 hover:underline">
          Analyser <ArrowRight size={14} />
        </Link>
      </div>
    </div>
  );
}

function CarteGroupe({ g, indice, peutTraiter, onChange }) {
  const [ouvert, setOuvert] = useState(false);
  const [liste, setListe] = useState(null);
  const filtre = g.alerte ? `alerte=${g.alerte}` : `commerce=${g.commerce}`;
  const couleur = g.urgence ? URG[g.urgence] : COULEURS.chocolat;
  const Icone = g.alerte ? Layers : Store;

  const charger = useCallback(() => {
    api.get(`/signalements/?${filtre}`).then(setListe).catch(() => setListe([]));
  }, [filtre]);
  const basculer = () => {
    if (!ouvert && liste === null) charger();
    setOuvert((o) => !o);
  };

  return (
    <article style={{ animationDelay: `${Math.min(indice, 8) * 60}ms`, borderLeftColor: couleur }}
      className="anim-fade-up group rounded-3xl border-l-4 bg-white shadow-lg shadow-slate-200/60 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl">
      <div role="button" tabIndex={0} aria-expanded={ouvert} onClick={basculer}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), basculer())}
        className="flex cursor-pointer gap-4 p-5 outline-none focus-visible:ring-2 focus-visible:ring-teal-600/40 sm:p-6">
        <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl transition duration-300 group-hover:rotate-6 group-hover:scale-110"
          style={{ background: `${couleur}22`, color: couleur }}><Icone size={22} /></span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-lg font-bold text-teal-600">{g.titre}</h3>
              <p className="flex items-center gap-1 text-sm text-slate-500"><MapPin size={14} /> {g.sous_titre}</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {g.urgence && <span className="rounded-full px-3 py-1 text-xs font-bold text-white" style={{ background: couleur }}>Urgence {g.urgence_label.toLowerCase()}</span>}
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">{g.nb} signalements · {g.nb_ouverts} ouvert(s)</span>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            {g.types.map((t) => <span key={t.label} className="rounded-full bg-slate-50 px-2.5 py-0.5 text-xs font-semibold text-slate-500">{t.label} × {t.n}</span>)}
          </div>
          <div className="mt-3"><BarreStatuts statuts={g.statuts} /></div>
          <div className="mt-3 flex items-center justify-between text-sm text-slate-400">
            <span>Dernier signalement : {formatDate(g.derniere_date)}</span>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-600">
              {ouvert ? "Réduire" : "Voir le groupe"}
              <ChevronDown size={16} className={`transition-transform duration-300 ${ouvert ? "rotate-180" : ""}`} />
            </span>
          </div>
        </div>
      </div>
      <div className={`grid transition-all duration-500 ease-out ${ouvert ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="space-y-2 border-t border-slate-100 px-5 pb-5 pt-4 sm:px-6 sm:pl-[88px]">
            {liste === null && <div className="h-16 animate-pulse rounded-2xl bg-slate-100" />}
            {liste?.map((s) => <LigneSignalement key={s.id} s={s} />)}
            {peutTraiter && liste && <ActionsGroupe ids={g.ids} onFait={() => { charger(); onChange(); }} />}
          </div>
        </div>
      </div>
    </article>
  );
}

function BlocDoublon({ titre, s, accent }) {
  return (
    <div className="rounded-2xl bg-slate-50 p-4" style={accent ? { boxShadow: `inset 3px 0 0 ${accent}` } : undefined}>
      <p className="text-xs font-bold uppercase tracking-wide text-slate-400">{titre} · #{s.id}</p>
      <p className="mt-1 text-sm font-bold text-slate-700">{s.commerce_nom || "Commerce non précisé"} · {formatDate(s.date_signalement)}</p>
      <p className="mt-1 text-sm text-slate-600">{s.description}</p>
    </div>
  );
}

function CarteDoublon({ d, indice, peutTraiter, onChange }) {
  const [msg, setMsg] = useState("");
  const rejeter = async () => {
    try {
      await api.post(`/signalements/${d.doublon.id}/doublon/`, { de: d.original.id });
      onChange();
    } catch (e) {
      setMsg(e.detail || "Action impossible.");
    }
  };
  return (
    <article style={{ animationDelay: `${Math.min(indice, 8) * 60}ms` }}
      className="anim-fade-up rounded-3xl border-l-4 border-violet-400 bg-white p-5 shadow-lg shadow-slate-200/60 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl sm:p-6">
      <div className="flex flex-wrap items-center gap-4">
        <Anneau pourcent={d.similarite} libelle="ressemblance" couleur="#7c5cbf" taille={84} />
        <div className="min-w-0 flex-1">
          <span className={`rounded-full px-3 py-1 text-xs font-bold ${TYPE_BADGES[d.original.type_anomalie]}`}>{d.original.type_label}</span>
          <p className="mt-2 text-sm text-slate-500">Même commerce, même type, descriptions presque identiques.</p>
        </div>
      </div>
      <div className="mt-4 grid items-center gap-2 md:grid-cols-[1fr_auto_1fr]">
        <BlocDoublon titre="Original" s={d.original} accent="#5f6a26" />
        <span className="mx-auto grid h-8 w-8 place-items-center rounded-full bg-violet-100 text-violet-600">
          <ArrowRight size={16} className="hidden md:block" /><ArrowDown size={16} className="md:hidden" />
        </span>
        <BlocDoublon titre="Doublon probable" s={d.doublon} accent="#7c5cbf" />
      </div>
      {msg && <p className="mt-2 text-sm text-rose-600">{msg}</p>}
      <div className="mt-4 flex flex-wrap justify-end gap-3">
        <Link to={`/anomalies/liees/${d.original.id}`} className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-semibold text-slate-600 transition hover:-translate-y-0.5 hover:bg-slate-50">Analyser</Link>
        {peutTraiter && (
          <button onClick={rejeter} className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white shadow-md transition hover:-translate-y-0.5 hover:bg-teal-700">
            <Copy size={14} /> Rejeter #{d.doublon.id} comme doublon
          </button>
        )}
      </div>
    </article>
  );
}

const ONGLETS = [
  ["alertes", "Alertes de zone", "signalements regroupés par zone", Layers, COULEURS.brique],
  ["recidivistes", "Commerces récidivistes", "3 signalements ou plus", Store, COULEURS.terracotta],
  ["doublons", "Doublons probables", "descriptions presque identiques", Copy, "#7c5cbf"],
];

function Accueil() {
  const [d, setD] = useState(null);
  const [erreur, setErreur] = useState("");
  const [onglet, setOnglet] = useState("alertes");

  const charger = useCallback(() => {
    api.get("/signalements/groupes/").then(setD).catch(() => setErreur("Impossible de charger les groupes."));
  }, []);
  useEffect(charger, [charger]);

  const concernes = useMemo(() => {
    if (!d) return 0;
    return new Set([...d.alertes, ...d.recidivistes].flatMap((g) => g.ids)).size;
  }, [d]);

  const liste = d?.[onglet] || [];
  return (
    <div>
      <h1 className="text-3xl font-extrabold text-teal-600">Anomalies liées</h1>
      <p className="text-slate-500">Repérez les signalements qui forment un même problème : alertes de zone, commerces récurrents, doublons.</p>
      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      {!d && !erreur && <div className="mt-6 h-28 animate-pulse rounded-2xl bg-slate-100" />}
      {d && (
        <section className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {ONGLETS.map(([code, titre, detail, Icone, couleur], i) => (
            <Kpi key={code} indice={i} Icone={Icone} titre={titre} valeur={d[code].length} detail={detail} couleur={couleur}
              onClick={() => setOnglet(code)} actif={onglet === code} />
          ))}
          <Kpi indice={3} Icone={Target} titre="Signalements concernés" valeur={concernes} detail="dans une alerte ou un commerce récidiviste" couleur={COULEURS.olive} />
        </section>
      )}

      <div className="mt-6 space-y-4">
        {d && liste.length === 0 && (
          <div className="anim-fade-up rounded-3xl bg-white p-12 text-center shadow">
            <p className="text-4xl">🔎</p>
            <p className="mt-2 font-semibold text-slate-600">Aucun groupe de ce type pour le moment.</p>
          </div>
        )}
        {onglet === "doublons"
          ? liste.map((x, i) => <CarteDoublon key={`${x.original.id}-${x.doublon.id}`} d={x} indice={i} peutTraiter={d.peut_traiter} onChange={charger} />)
          : liste.map((g, i) => <CarteGroupe key={g.cle} g={g} indice={i} peutTraiter={d.peut_traiter} onChange={charger} />)}
      </div>
    </div>
  );
}

// ---------- analyse d'un signalement ----------
function Info({ titre, detail, indice, children }) {
  return (
    <div style={{ animationDelay: `${indice * 70}ms` }} className="anim-fade-up rounded-2xl bg-white p-5 shadow-md shadow-slate-200/60">
      <div className="text-2xl font-extrabold text-teal-600">{children}</div>
      <p className="text-sm font-semibold text-slate-600">{titre}</p>
      {detail && <p className="text-xs text-slate-400">{detail}</p>}
    </div>
  );
}

function Meter({ score, couleur }) {
  const [v, setV] = useState(0);
  useEffect(() => { const t = setTimeout(() => setV(Math.min(score / SCORE_MAX, 1) * 100), 150); return () => clearTimeout(t); }, [score]);
  return (
    <div className="flex items-center gap-2" title={`Score ${score}`}>
      <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-100">
        <div className="h-full rounded-full transition-all duration-1000" style={{ width: `${v}%`, background: couleur }} />
      </div>
      <span className="text-xs font-bold text-slate-500">{score} pts</span>
    </div>
  );
}

function CarteLien({ s, motifs, force, score, central, indice, action }) {
  const [libelle, couleur] = force ? FORCE[force] : ["Signalement analysé", COULEURS.chocolat];
  return (
    <article style={{ animationDelay: `${Math.min(indice, 8) * 60}ms`, borderLeftColor: couleur }}
      className={`anim-fade-up rounded-3xl border-l-4 bg-white p-5 shadow-lg shadow-slate-200/60 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl sm:p-6 ${central ? "ring-2 ring-teal-600/25" : ""}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{central ? "Signalement analysé · " : ""}#{s.id}</p>
          <h3 className="text-lg font-bold text-teal-600">{s.commerce_nom || "Commerce non précisé"}</h3>
          {s.zone_nom && <p className="flex items-center gap-1 text-sm text-slate-500"><MapPin size={14} /> {s.zone_nom} · {s.gouvernorat}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {force && <span className="rounded-full px-3 py-1 text-xs font-bold text-white" style={{ background: couleur }}>{libelle}</span>}
          <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUT_BADGES[s.statut]}`}>{s.statut_label}</span>
          <span className={`rounded-full px-3 py-1 text-xs font-bold ${TYPE_BADGES[s.type_anomalie]}`}>{s.type_label}</span>
        </div>
      </div>
      <p className="mt-3 text-slate-600">{s.description}</p>
      {motifs && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {motifs.map((m) => <span key={m.code} className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${MOTIF_BADGES[m.code]}`}>{m.label}</span>)}
          </div>
          <Meter score={score} couleur={couleur} />
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-sm">
        <span className="text-xs text-slate-400">{formatDate(s.date_signalement)}{s.inspecteur_nom && <> · par {s.inspecteur_nom}</>}</span>
        <div className="flex items-center gap-3">
          {action}
          <Link to={`/anomalies/${s.id}`} className="font-semibold text-teal-600 hover:underline">Détails</Link>
          {!central && <Link to={`/anomalies/liees/${s.id}`} className="font-semibold text-teal-600 hover:underline">Analyser</Link>}
        </div>
      </div>
    </article>
  );
}

function Analyse({ id }) {
  const navigate = useNavigate();
  const [tous, setTous] = useState([]);
  const [d, setD] = useState(null);
  const [erreur, setErreur] = useState("");
  const [force, setForce] = useState("");

  useEffect(() => {
    api.get("/signalements/").then(setTous).catch(() => setErreur("Impossible de charger les signalements."));
  }, []);

  const charger = useCallback(() => {
    api.get(`/signalements/${id}/analyse/`).then(setD).catch(() => setErreur("Signalement introuvable."));
  }, [id]);
  useEffect(charger, [charger]);

  const courant = d && String(d.signalement.id) === id ? d : null;
  const peutTraiter = courant?.signalement.peut_traiter;

  const marquerDoublon = async (s) => {
    setErreur("");
    try {
      await api.post(`/signalements/${s.id}/doublon/`, { de: id });
      charger();
    } catch (e) {
      setErreur(e.detail || "Action impossible.");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <Link to="/anomalies/liees" className="text-sm font-semibold text-teal-600 hover:underline">← Tous les groupes</Link>
        <h1 className="mt-1 text-3xl font-extrabold text-teal-600">Analyse du signalement #{id}</h1>
      </div>

      <label className="block max-w-xl text-sm font-semibold text-slate-600">Changer de signalement
        <select className={`${champ} mt-1`} value={id} onChange={(e) => { setForce(""); navigate(`/anomalies/liees/${e.target.value}`); }}>
          {tous.map((s) => <option key={s.id} value={s.id}>#{s.id} · {s.type_label} · {s.commerce_nom || "sans commerce"}</option>)}
        </select>
      </label>

      {erreur && <p className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {!courant && !erreur && <div className="h-40 animate-pulse rounded-3xl bg-slate-100" />}

      {courant && (() => {
        const { resume: r, liees, signalement } = courant;
        const ids = [signalement.id, ...liees.map((l) => l.id)];
        const nb = { FORTE: 0, MOYENNE: 0, FAIBLE: 0 };
        liees.forEach((l) => { nb[l.force] += 1; });
        const visibles = liees.filter((l) => !force || l.force === force);
        return (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Kpi indice={0} Icone={Link2} titre="Anomalies liées" valeur={r.nb_liees} detail="autour de ce signalement" couleur={COULEURS.terracotta} />
              <Info indice={1} titre="Étendue" detail="dans l'ensemble du groupe"><span className="text-xl">{r.nb_commerces} commerce(s) · {r.nb_zones} zone(s)</span></Info>
              <Info indice={2} titre="Urgence de l'alerte" detail="selon le nombre de signalements de la zone">
                {r.urgence
                  ? <span className="inline-flex items-center gap-2 rounded-full px-3 py-1 text-base text-white" style={{ background: URG[r.urgence] }}><Siren size={16} /> {r.urgence_label}</span>
                  : <span className="text-slate-300">—</span>}
              </Info>
              <Info indice={3} titre="Avancement" detail={`${r.nb_ouverts} ouvert(s) sur ${ids.length}`}><BarreStatuts statuts={r.statuts} /></Info>
            </div>

            <CarteLien s={signalement} central indice={0} />

            {peutTraiter && liees.length > 0 && <ActionsGroupe ids={ids} onFait={charger} />}

            {liees.length > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                {[["", "Tous", liees.length], ["FORTE", "Liens forts", nb.FORTE], ["MOYENNE", "Moyens", nb.MOYENNE], ["FAIBLE", "Faibles", nb.FAIBLE]].map(([code, label, n]) => (
                  <button key={code || "tous"} onClick={() => setForce(code)}
                    className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold transition hover:-translate-y-0.5 ${
                      force === code ? "bg-teal-600 text-white shadow-md" : "bg-white text-slate-500 shadow-sm hover:text-teal-600 hover:shadow-md"}`}>
                    {code && <span className="h-2 w-2 rounded-full" style={{ background: FORCE[code][1] }} />}{label}
                    <span className={`rounded-full px-1.5 text-xs ${force === code ? "bg-white/20" : "bg-slate-100 text-slate-500"}`}>{n}</span>
                  </button>
                ))}
              </div>
            )}

            {liees.length === 0 && (
              <div className="anim-fade-up rounded-3xl bg-white p-12 text-center shadow">
                <p className="text-4xl">🧩</p>
                <p className="mt-2 font-semibold text-slate-600">Aucune anomalie liée à ce signalement.</p>
              </div>
            )}
            {visibles.map((l, i) => (
              <CarteLien key={l.id} s={l} motifs={l.motifs} force={l.force} score={l.score} indice={i}
                action={peutTraiter && l.statut !== "REJETE" && l.motifs.some((m) => m.code === "doublon") && (
                  <button onClick={() => marquerDoublon(l)} className="inline-flex items-center gap-1 font-semibold text-violet-600 hover:underline">
                    <Copy size={14} /> Doublon du #{id}
                  </button>
                )} />
            ))}
          </>
        );
      })()}
    </div>
  );
}

export default function AnomaliesLiees() {
  const { id } = useParams();
  return id ? <Analyse key={id} id={id} /> : <Accueil />;
}
