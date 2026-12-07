import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Bell, BellRing, CalendarX, ChevronDown, Flame, HelpCircle, Layers, LayoutGrid, List, MapPin, MapPinned, Package,
  ShieldAlert, Siren, Tag, Timer,
} from "lucide-react";
import { Kpi } from "../components/AnomaliesStats.jsx";
import { Anneau, ActionsGroupe, BarreStatuts } from "../components/GroupeUi.jsx";
import { api } from "../api.js";
import { STATUT_BADGES, TYPE_BADGES, URGENCES, formatDate } from "../anomaliesConfig.js";
import { COULEURS } from "../couleurs.js";

// Teinte + icône de chaque niveau d'urgence (le niveau dépend du nombre de signalements de la zone)
const URG = {
  CRITIQUE: { couleur: "#c4442b", Icone: Flame, texte: "text-white" },
  ELEVEE: { couleur: "#d2642f", Icone: Siren, texte: "text-white" },
  MOYENNE: { couleur: "#e8b44a", Icone: BellRing, texte: "text-amber-950" },
  FAIBLE: { couleur: "#3f7f93", Icone: Bell, texte: "text-white" },
};
const SEUIL_CRITIQUE = 5;
const TYPE_ICONES = { PRIX_ABUSIF: Tag, STOCKAGE_EXCESSIF: Package, PRODUIT_PERIME: CalendarX, AUTRE: HelpCircle };

// Jauge de pression : 5 crans = les 5 signalements qui font passer une zone en alerte critique.
function Jauge({ n, couleur }) {
  return (
    <div className="flex items-center gap-2" title={`${n} signalement(s) · seuil critique : ${SEUIL_CRITIQUE}`}>
      <div className="flex gap-1">
        {Array.from({ length: SEUIL_CRITIQUE }, (_, i) => (
          <span key={i} className="h-2.5 w-5 rounded-full transition-all duration-500" style={{ background: i < n ? couleur : "#efe6d4", transitionDelay: `${i * 70}ms` }} />
        ))}
      </div>
      <span className="text-xs font-semibold text-slate-400">{n >= SEUIL_CRITIQUE ? `${n} (seuil dépassé)` : `${n} / ${SEUIL_CRITIQUE}`}</span>
    </div>
  );
}

function CarteAlerte({ a, indice, onChange }) {
  const [ouvert, setOuvert] = useState(false);
  const u = URG[a.niveau_urgence];
  const statuts = { NOUVEAU: 0, EN_COURS: 0, RESOLU: 0, REJETE: 0 };
  a.signalements.forEach((s) => { statuts[s.statut] += 1; });
  const ouverts = statuts.NOUVEAU + statuts.EN_COURS;
  const peutTraiter = a.signalements[0]?.peut_traiter;

  return (
    <article style={{ animationDelay: `${Math.min(indice, 8) * 60}ms`, borderLeftColor: u.couleur }}
      className="anim-fade-up group rounded-3xl border-l-4 bg-white shadow-lg shadow-slate-200/60 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl">
      <div role="button" tabIndex={0} aria-expanded={ouvert} onClick={() => setOuvert((o) => !o)}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), setOuvert((o) => !o))}
        className="flex cursor-pointer gap-4 p-5 outline-none focus-visible:ring-2 focus-visible:ring-teal-600/40 sm:p-6">
        <span className="relative grid h-12 w-12 shrink-0 place-items-center rounded-2xl transition duration-300 group-hover:rotate-6 group-hover:scale-110"
          style={{ background: `${u.couleur}22`, color: u.couleur }}>
          <u.Icone size={22} />
          {a.niveau_urgence === "CRITIQUE" && ouverts > 0 && (
            <span className="absolute -right-1 -top-1 flex h-3 w-3">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full opacity-75" style={{ background: u.couleur }} />
              <span className="relative inline-flex h-3 w-3 rounded-full" style={{ background: u.couleur }} />
            </span>
          )}
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Alerte #{a.id}</p>
              <h3 className="flex flex-wrap items-center gap-x-2 text-lg font-bold text-teal-600">
                <MapPin size={16} /> {a.zone_nom} <span className="text-sm font-normal text-slate-400">· {a.gouvernorat}</span>
              </h3>
            </div>
            <span className={`rounded-full px-3 py-1 text-xs font-bold ${u.texte}`} style={{ background: u.couleur }}>{a.urgence_label}</span>
          </div>

          <p className="mt-2 text-slate-600">{a.message}</p>

          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <Jauge n={a.nb_signalements} couleur={u.couleur} />
            <BarreStatuts statuts={statuts} />
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-slate-400">
            <span>Créée le {formatDate(a.date_creation)}</span>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-600">
              {a.nb_signalements} signalement(s) · {ouvert ? "Réduire" : "Voir"}
              <ChevronDown size={16} className={`transition-transform duration-300 ${ouvert ? "rotate-180" : ""}`} />
            </span>
          </div>
        </div>
      </div>

      <div className={`grid transition-all duration-500 ease-out ${ouvert ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="space-y-3 border-t border-slate-100 px-5 pb-5 pt-4 sm:px-6 sm:pl-[88px]">
            {a.signalements.map((s) => {
              const Icone = TYPE_ICONES[s.type_anomalie] || HelpCircle;
              return (
                <div key={s.id} className="flex items-start gap-3 rounded-2xl bg-slate-50 px-4 py-3">
                  <span className={`mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-xl ${TYPE_BADGES[s.type_anomalie]}`}><Icone size={16} /></span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <Link to={`/anomalies/${s.id}`} className="font-bold text-slate-700 hover:text-teal-600 hover:underline">
                        #{s.id} · {s.commerce_nom || "Commerce non précisé"}
                      </Link>
                      <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${STATUT_BADGES[s.statut]}`}>{s.statut_label}</span>
                    </div>
                    <p className="line-clamp-2 text-sm text-slate-600">{s.description}</p>
                  </div>
                </div>
              );
            })}
            <div className="flex flex-wrap items-center gap-4 text-sm">
              {a.signalements[0] && (
                <Link to={`/anomalies/liees/${a.signalements[0].id}`} className="inline-flex items-center gap-1 font-semibold text-teal-600 hover:underline">
                  <Layers size={15} /> Analyser les anomalies liées
                </Link>
              )}
              <Link to={`/anomalies?statut=NOUVEAU`} className="inline-flex items-center gap-1 font-semibold text-teal-600 hover:underline">
                Voir les signalements à traiter
              </Link>
            </div>
            {peutTraiter && <ActionsGroupe ids={a.signalements.map((s) => s.id)} onFait={onChange} libelle="Traiter tous les signalements de l'alerte" />}
          </div>
        </div>
      </div>
    </article>
  );
}

export default function Alertes() {
  const [params, setParams] = useSearchParams();
  const urgence = params.get("urgence") || "";
  const gouv = params.get("gouvernorat") || "";
  const [alertes, setAlertes] = useState(null);
  const [erreur, setErreur] = useState("");
  const [vue, setVue] = useState("liste");

  const charger = useCallback(() => {
    api.get("/alertes/").then((r) => { setAlertes(r); setErreur(""); }).catch(() => setErreur("Impossible de charger les alertes."));
  }, []);
  useEffect(charger, [charger]);

  const changer = (valeurs) => {
    const suivant = new URLSearchParams(params);
    Object.entries(valeurs).forEach(([k, v]) => (v ? suivant.set(k, v) : suivant.delete(k)));
    setParams(suivant, { replace: true });
  };

  const chiffres = useMemo(() => {
    const liste = alertes || [];
    const parNiveau = Object.fromEntries(URGENCES.map(([c]) => [c, 0]));
    const gouvernorats = {};
    const uniques = new Map();
    liste.forEach((a) => {
      parNiveau[a.niveau_urgence] += 1;
      gouvernorats[a.gouvernorat] = (gouvernorats[a.gouvernorat] || 0) + 1;
      a.signalements.forEach((s) => uniques.set(s.id, s.statut));
    });
    const ouverts = [...uniques.values()].filter((st) => st === "NOUVEAU" || st === "EN_COURS").length;
    return { parNiveau, gouvernorats, nbSignalements: uniques.size, ouverts, total: liste.length };
  }, [alertes]);

  const visibles = (alertes || []).filter((a) => (!urgence || a.niveau_urgence === urgence) && (!gouv || a.gouvernorat === gouv));
  const prioritaires = chiffres.parNiveau.CRITIQUE + chiffres.parNiveau.ELEVEE;
  const pourcentPrio = chiffres.total ? Math.round((prioritaires / chiffres.total) * 100) : 0;
  const cle = Object.keys(chiffres.gouvernorats).sort();

  return (
    <div>
      <div>
        <h1 className="text-3xl font-extrabold text-teal-600">Alertes prioritaires</h1>
        <p className="text-slate-500">Les signalements d'une même zone sont regroupés en alertes, les plus urgentes en premier.</p>
      </div>

      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      {!alertes && !erreur && <div className="mt-6 h-28 animate-pulse rounded-2xl bg-slate-100" />}
      {alertes && (
        <>
          <section className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi indice={0} Icone={ShieldAlert} titre="Alertes actives" valeur={chiffres.total} detail="toutes zones confondues" couleur={COULEURS.terracotta}
              onClick={() => setParams({}, { replace: true })} />
            <Kpi indice={1} Icone={Layers} titre="Signalements regroupés" valeur={chiffres.nbSignalements} detail="dans une alerte" couleur={COULEURS.brique} />
            <Kpi indice={2} Icone={Timer} titre="À traiter" valeur={chiffres.ouverts} detail="nouveaux ou en cours" couleur={COULEURS.dore} />
            <Kpi indice={3} Icone={MapPinned} titre="Gouvernorats touchés" valeur={cle.length} detail="au moins une alerte" couleur={COULEURS.olive} />
          </section>

          <section className="anim-fade-up mt-6 flex flex-wrap items-center gap-6 rounded-3xl bg-white p-5 shadow-md shadow-slate-200/60" style={{ animationDelay: "280ms" }}>
            <Anneau pourcent={pourcentPrio} libelle="urgentes" couleur="#c4442b" />
            <div className="min-w-[260px] flex-1">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-sm font-extrabold uppercase tracking-wide text-teal-600">Répartition par urgence</h2>
                {urgence && <button onClick={() => changer({ urgence: "" })} className="text-xs font-semibold text-slate-400 underline-offset-2 hover:text-teal-600 hover:underline">Tout afficher</button>}
              </div>
              <div className="flex h-14 gap-1.5">
                {URGENCES.map(([code, label]) => {
                  const n = chiffres.parNiveau[code];
                  const u = URG[code];
                  const actif = urgence === code;
                  return (
                    <button key={code} onClick={() => changer({ urgence: actif ? "" : code })} title={`${label} : ${n}`}
                      style={{ flexGrow: Math.max(n, 2), flexBasis: 0, minWidth: 74, background: u.couleur }}
                      className={`${u.texte} flex flex-col items-start justify-center rounded-xl px-3 text-left transition-all duration-300 hover:-translate-y-0.5 hover:shadow-lg ${
                        urgence && !actif ? "opacity-35 saturate-50" : ""} ${actif ? "ring-2 ring-teal-600 ring-offset-2" : ""}`}>
                      <span className="text-lg font-extrabold leading-none">{n}</span>
                      <span className="text-xs font-semibold opacity-90">{label}</span>
                    </button>
                  );
                })}
              </div>
              <p className="mt-2 text-xs text-slate-400">Une zone passe en alerte critique à {SEUIL_CRITIQUE} signalements. Cliquez sur un segment pour filtrer.</p>
            </div>
          </section>

          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {[["", "Tous"], ...cle.map((g) => [g, g])].map(([code, label]) => (
                <button key={code || "tous"} onClick={() => changer({ gouvernorat: code })}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold transition duration-200 hover:-translate-y-0.5 ${
                    gouv === code ? "bg-teal-600 text-white shadow-md" : "bg-white text-slate-500 shadow-sm hover:text-teal-600 hover:shadow-md"}`}>
                  {code && <MapPin size={13} />}{label}
                  {code && <span className={`rounded-full px-1.5 text-xs ${gouv === code ? "bg-white/20" : "bg-slate-100 text-slate-500"}`}>{chiffres.gouvernorats[code]}</span>}
                </button>
              ))}
            </div>
            <div className="flex rounded-xl bg-white p-1 shadow-sm" role="group" aria-label="Affichage">
              {[["liste", List, "Liste"], ["grille", LayoutGrid, "Grille"]].map(([code, Icone, label]) => (
                <button key={code} onClick={() => setVue(code)} aria-pressed={vue === code} title={label}
                  className={`grid h-8 w-9 place-items-center rounded-lg transition ${vue === code ? "bg-teal-600 text-white" : "text-slate-400 hover:text-teal-600"}`}>
                  <Icone size={16} />
                </button>
              ))}
            </div>
          </div>

          <p className="mt-5 text-sm text-slate-500" aria-live="polite">{visibles.length} alerte(s)</p>
          <div className={`mt-3 ${vue === "grille" ? "grid items-start gap-4 lg:grid-cols-2" : "space-y-4"}`}>
            {visibles.length === 0 && (
              <div className="anim-fade-up rounded-3xl bg-white p-12 text-center shadow lg:col-span-2">
                <p className="text-4xl">✅</p>
                <p className="mt-2 font-semibold text-slate-600">{urgence || gouv ? "Aucune alerte ne correspond à ce filtre." : "Aucune alerte pour le moment."}</p>
                {(urgence || gouv) && (
                  <button onClick={() => setParams({}, { replace: true })} className="mt-3 rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700">Réinitialiser les filtres</button>
                )}
              </div>
            )}
            {visibles.map((a, i) => <CarteAlerte key={a.id} a={a} indice={i} onChange={charger} />)}
          </div>
        </>
      )}
    </div>
  );
}
