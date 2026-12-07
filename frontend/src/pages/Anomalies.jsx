import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  AlertTriangle, CalendarDays, CalendarX, ChevronLeft, ChevronRight, HelpCircle, LayoutGrid, List, Package, Plus,
  Tag, X,
} from "lucide-react";
import AnomaliesStats from "../components/AnomaliesStats.jsx";
import CarteSignalement from "../components/CarteSignalement.jsx";
import PipelineStatuts from "../components/PipelineStatuts.jsx";
import { api } from "../api.js";
import { useAuth } from "../auth/context.js";
import { TAILLES_PAGE, TYPES } from "../anomaliesConfig.js";

const ICONES = { PRIX_ABUSIF: Tag, STOCKAGE_EXCESSIF: Package, PRODUIT_PERIME: CalendarX, AUTRE: HelpCircle };
const ilYa = (n) => new Date(Date.now() - n * 864e5).toISOString().slice(0, 10);

// Le statut, le type, la période et la page vivent dans l'adresse (?statut=EN_COURS&type=PRIX_ABUSIF&page=2) :
// on peut donc partager / recharger la page, et « Retour » retrouve la même liste.
const FILTRES = ["statut", "type", "date_min"];

export default function Anomalies() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const p = (nom, defaut = "") => params.get(nom) ?? defaut;
  const page = Number(p("page", "1")) || 1;
  const taille = TAILLES_PAGE[0];

  const [reponse, setReponse] = useState({ count: 0, pages: 1, results: [], requete: null });
  const [stats, setStats] = useState(null);          // KPI + compteurs par statut
  const [erreur, setErreur] = useState("");
  const [version, setVersion] = useState(0);         // incrémenté pour recharger après un changement
  const [aSupprimer, setASupprimer] = useState(null); // signalement en attente de confirmation
  const [vue, setVue] = useState("liste");           // « liste » ou « grille »

  useEffect(() => {
    api.get("/signalements/stats/").then(setStats).catch(() => {});
  }, [version]);

  // modifie un filtre ; tout changement de filtre ramène à la page 1
  const changer = (valeurs, garderPage = false) => {
    const suivant = new URLSearchParams(params);
    Object.entries(valeurs).forEach(([k, v]) => (v ? suivant.set(k, v) : suivant.delete(k)));
    if (!garderPage) suivant.delete("page");
    setParams(suivant, { replace: true });
  };

  const requete = useMemo(() => {
    const q = new URLSearchParams();
    FILTRES.forEach((k) => params.get(k) && q.set(k, params.get(k)));
    q.set("page", String(page));
    q.set("taille", String(taille));
    return q.toString();
  }, [params, page, taille]);

  useEffect(() => {
    api
      .get(`/signalements/?${requete}`)
      .then((r) => { setReponse({ ...r, requete }); setErreur(""); })
      .catch((e) => {
        // page hors limites (ex. après une suppression) : on revient à la 1re page
        if (e.status === 404 && page > 1) changer({ page: "" });
        else setErreur("Impossible de charger les signalements.");
      });
  }, [requete, version]); // eslint-disable-line react-hooks/exhaustive-deps

  const confirmerSuppression = async () => {
    const s = aSupprimer;
    setASupprimer(null);
    setErreur("");
    try {
      await api.delete(`/signalements/${s.id}/`);
      setVersion((v) => v + 1);
    } catch (e) {
      setErreur(e.detail || "Suppression impossible.");
    }
  };

  const { count, pages, results } = reponse;
  const chargement = reponse.requete !== requete && !erreur;   // la réponse affichée n'est pas celle de la requête en cours
  const filtresActifs = FILTRES.some((k) => p(k));
  const semaineActive = p("date_min") === ilYa(7);

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-teal-600">Anomalies signalées</h1>
          <p className="text-slate-500">
            {user?.role === "COMMERCANT"
              ? "Signalements liés à vos commerces."
              : "Signalements enregistrés par les inspecteurs sur le terrain."}
          </p>
        </div>
        <Link to="/anomalies/nouveau" className="inline-flex items-center gap-2 rounded-2xl bg-emerald-600 px-5 py-3 font-semibold text-white shadow-lg shadow-emerald-600/30 transition hover:-translate-y-0.5 hover:bg-emerald-700 hover:shadow-xl">
          <Plus size={18} /> Nouveau signalement
        </Link>
      </div>

      <AnomaliesStats d={stats} semaineActive={semaineActive}
        onTous={() => setParams({}, { replace: true })}
        onSemaine={() => changer({ date_min: semaineActive ? "" : ilYa(7) })} />

      <PipelineStatuts stats={stats} statut={p("statut")} onChoisir={(code) => changer({ statut: code })} />

      {/* ---------- filtres par type + vue ---------- */}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {TYPES.map(([code, label]) => {
            const Icone = ICONES[code];
            const actif = p("type") === code;
            return (
              <button key={code || "tous"} onClick={() => changer({ type: code })}
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-semibold transition duration-200 hover:-translate-y-0.5 ${
                  actif ? "bg-teal-600 text-white shadow-md" : "bg-white text-slate-500 shadow-sm hover:text-teal-600 hover:shadow-md"}`}>
                {Icone && <Icone size={14} />}{label}
              </button>
            );
          })}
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

      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      <div className="mt-5 flex flex-wrap items-center gap-2 text-sm text-slate-500">
        <p aria-live="polite">{chargement ? "Chargement…" : count === 0 ? "Aucun résultat" : `${count} signalement(s)`}</p>
        {p("date_min") && (
          <button onClick={() => changer({ date_min: "" })}
            className="inline-flex items-center gap-1 rounded-full bg-teal-600/10 px-3 py-1 text-xs font-bold text-teal-600 hover:bg-teal-600/20">
            <CalendarDays size={12} /> Depuis le {p("date_min").split("-").reverse().join("/")} <X size={12} />
          </button>
        )}
      </div>

      <div className={`mt-3 ${vue === "grille" ? "grid items-start gap-4 lg:grid-cols-2" : "space-y-4"}`}>
        {results.length === 0 && !erreur && !chargement && (
          <div className="anim-fade-up rounded-3xl bg-white p-12 text-center shadow lg:col-span-2">
            <p className="text-4xl">🗂️</p>
            <p className="mt-2 font-semibold text-slate-600">{filtresActifs ? "Aucun signalement ne correspond à ce filtre." : "Aucun signalement pour le moment."}</p>
            {filtresActifs && (
              <button onClick={() => setParams({}, { replace: true })} className="mt-3 rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700">
                Réinitialiser les filtres
              </button>
            )}
          </div>
        )}
        {chargement && results.length === 0 && [0, 1, 2].map((i) => <div key={i} className="h-36 animate-pulse rounded-3xl bg-white/70" />)}
        {results.map((s, i) => (
          <CarteSignalement key={s.id} s={s} indice={i} onSupprimer={setASupprimer} onChange={() => setVersion((v) => v + 1)} />
        ))}
      </div>

      {/* ---------- pagination ---------- */}
      {pages > 1 && (
        <nav className="mt-6 flex items-center justify-center gap-3" aria-label="Pagination">
          <button disabled={page <= 1} onClick={() => changer({ page: String(page - 1) }, true)}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-600 transition hover:-translate-y-0.5 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">
            <ChevronLeft size={16} /> Précédent
          </button>
          <span className="text-sm font-semibold text-slate-600">Page {page} / {pages}</span>
          <button disabled={page >= pages} onClick={() => changer({ page: String(page + 1) }, true)}
            className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-600 transition hover:-translate-y-0.5 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40">
            Suivant <ChevronRight size={16} />
          </button>
        </nav>
      )}

      {aSupprimer && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-900/50 px-4" onClick={() => setASupprimer(null)}>
          <div role="alertdialog" aria-modal="true" onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-3xl bg-white p-8 shadow-2xl">
            <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-rose-50 text-rose-500">
              <AlertTriangle size={28} />
            </div>
            <h2 className="mt-4 text-center text-xl font-extrabold text-slate-800">Supprimer ce signalement ?</h2>
            <p className="mt-2 text-center text-slate-500">
              Le signalement <strong className="text-slate-800">#{aSupprimer.id}</strong>
              {aSupprimer.commerce_nom && <> ({aSupprimer.commerce_nom})</>} sera supprimé définitivement,
              avec ses photos et ses commentaires, et l'alerte de sa zone sera mise à jour. Cette action est <strong>irréversible</strong>.
            </p>
            <div className="mt-7 flex justify-center gap-3">
              <button autoFocus onClick={() => setASupprimer(null)}
                className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">
                Annuler
              </button>
              <button onClick={confirmerSuppression}
                className="rounded-xl bg-rose-600 px-5 py-2.5 font-semibold text-white shadow-lg shadow-rose-600/30 hover:bg-rose-700">
                Oui, supprimer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
