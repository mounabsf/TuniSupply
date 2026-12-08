import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import {
  ArrowLeft, ArrowRight, Clock, ImagePlus, Link2, MapPin, MessageSquare, Pencil, Send, Trash2, X,
} from "lucide-react";
import { api } from "../api.js";
import { MAX_PHOTOS, verifierFichiers } from "../photos.js";
import { STATUTS, STATUT_BADGES, TYPE_BADGES, formatDate } from "../anomaliesConfig.js";

const champ = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";
const carte = "rounded-3xl bg-white p-6 shadow-lg shadow-slate-200/60";

const Badge = ({ code, label }) => (
  <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUT_BADGES[code]}`}>{label}</span>
);

export default function AnomalieDetail() {
  const { id } = useParams();
  const { state } = useLocation();
  const [s, setS] = useState(null);
  const [erreur, setErreur] = useState("");
  const [grande, setGrande] = useState(null);          // photo affichée en grand
  const [statut, setStatut] = useState("");
  const [note, setNote] = useState("");
  const [texte, setTexte] = useState("");
  const [occupe, setOccupe] = useState(false);
  const entreePhotos = useRef(null);

  const charger = useCallback(() => {
    api.get(`/signalements/${id}/`)
      .then((r) => { setS(r); setStatut(r.statut); })
      .catch((e) => setErreur(e.status === 404 ? "Signalement introuvable." : "Impossible de charger ce signalement."));
  }, [id]);
  useEffect(charger, [charger]);

  // Échap ferme la photo agrandie
  useEffect(() => {
    if (!grande) return;
    const f = (e) => e.key === "Escape" && setGrande(null);
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [grande]);

  // exécute une action d'API en gérant erreur + rechargement
  const agir = async (fn) => {
    setErreur("");
    setOccupe(true);
    try { await fn(); charger(); }
    catch (e) { setErreur(e.detail || e.note?.[0] || e.texte?.[0] || e.statut?.[0] || "Action impossible."); }
    finally { setOccupe(false); }
  };

  const changerStatut = (e) => {
    e.preventDefault();
    agir(async () => {
      await api.post(`/signalements/${id}/statut/`, { statut, note });
      setNote("");
    });
  };

  const commenter = (e) => {
    e.preventDefault();
    if (!texte.trim()) return;
    agir(async () => { await api.post(`/signalements/${id}/commentaires/`, { texte }); setTexte(""); });
  };

  const ajouterPhotos = (e) => {
    const { ok, erreur: msg } = verifierFichiers([...e.target.files], s.photos.length);
    e.target.value = "";
    if (msg) setErreur(msg);
    if (!ok.length) return;
    agir(async () => {
      const fd = new FormData();
      ok.forEach((f) => fd.append("images", f));
      await api.upload(`/signalements/${id}/photos/`, fd);
    });
  };

  if (!s) {
    return erreur
      ? <div><p className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>
          <Link to="/anomalies" className="mt-4 inline-flex items-center gap-1 font-semibold text-emerald-600"><ArrowLeft size={16} /> Retour à la liste</Link></div>
      : <div className="h-64 animate-pulse rounded-3xl bg-slate-100" />;
  }

  const historique = [...s.historique].reverse();   // le plus récent en haut

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Link to="/anomalies" className="inline-flex items-center gap-1 text-sm font-semibold text-emerald-600 hover:text-emerald-700">
        <ArrowLeft size={16} /> Retour aux signalements
      </Link>

      {state?.avertissement && <p className="rounded-2xl bg-amber-50 p-3 text-sm text-amber-700">{state.avertissement}</p>}
      {erreur && <p className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      {/* ---------- en-tête ---------- */}
      <section className={carte}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Signalement #{s.id}</p>
            <h1 className="text-2xl font-extrabold text-slate-800">{s.commerce_nom || "Commerce non précisé"}</h1>
            {s.zone_nom && (
              <p className="mt-1 flex items-center gap-1 text-sm text-slate-500"><MapPin size={14} /> {s.zone_nom} · {s.gouvernorat}</p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge code={s.statut} label={s.statut_label} />
            <span className={`rounded-full px-3 py-1 text-xs font-bold ${TYPE_BADGES[s.type_anomalie]}`}>{s.type_label}</span>
          </div>
        </div>
        <p className="mt-4 whitespace-pre-line text-slate-600">{s.description}</p>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm text-slate-400">
          <span>{formatDate(s.date_signalement)}{s.inspecteur_nom && <> · par {s.inspecteur_nom}</>}</span>
          <div className="flex flex-wrap items-center gap-3">
            <Link to={`/anomalies/liees/${s.id}`} className="inline-flex items-center gap-1 font-semibold text-emerald-600 hover:text-emerald-700">
              <Link2 size={15} /> Anomalies liées
            </Link>
            {s.peut_modifier && (
              <Link to={`/anomalies/${s.id}/modifier`}
                className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 font-semibold text-slate-600 hover:bg-slate-50">
                <Pencil size={14} /> Modifier
              </Link>
            )}
          </div>
        </div>
      </section>

      {/* ---------- photos de preuve ---------- */}
      <section className={carte}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-extrabold text-slate-800">Photos de preuve ({s.photos.length})</h2>
          {s.peut_modifier && s.photos.length < MAX_PHOTOS && (
            <>
              <button disabled={occupe} onClick={() => entreePhotos.current?.click()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50">
                <ImagePlus size={16} /> Ajouter
              </button>
              <input ref={entreePhotos} type="file" multiple hidden accept="image/jpeg,image/png,image/webp,image/gif" onChange={ajouterPhotos} />
            </>
          )}
        </div>
        {s.photos.length === 0 ? (
          <p className="mt-4 text-sm text-slate-400">Aucune photo jointe à ce signalement.</p>
        ) : (
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
            {s.photos.map((ph) => (
              <div key={ph.id} className="group relative aspect-square overflow-hidden rounded-2xl border border-slate-200">
                <button onClick={() => setGrande(ph)} className="h-full w-full" aria-label="Agrandir la photo">
                  <img src={ph.url} alt="Photo de preuve" loading="lazy" className="h-full w-full object-cover transition group-hover:scale-105" />
                </button>
                {ph.peut_supprimer && (
                  <button aria-label="Supprimer la photo" disabled={occupe}
                    onClick={() => agir(() => api.delete(`/signalements/${id}/photos/${ph.id}/`))}
                    className="absolute right-2 top-2 grid h-7 w-7 place-items-center rounded-full bg-slate-900/70 text-white hover:bg-rose-600">
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ---------- suivi du traitement ---------- */}
      <section className={carte}>
        <h2 className="text-lg font-extrabold text-slate-800">Suivi du traitement</h2>

        {s.peut_traiter && (
          <form onSubmit={changerStatut} className="mt-4 grid gap-3 rounded-2xl bg-slate-50 p-4 sm:grid-cols-[180px_1fr_auto] sm:items-end">
            <label className="text-xs font-semibold text-slate-500">Nouveau statut
              <select className={`${champ} mt-1`} value={statut} onChange={(e) => setStatut(e.target.value)}>
                {STATUTS.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
              </select>
            </label>
            <label className="text-xs font-semibold text-slate-500">
              Note {statut === "REJETE" ? <span className="text-rose-500">(motif obligatoire)</span> : "(facultatif)"}
              <input className={`${champ} mt-1`} value={note} maxLength={500} onChange={(e) => setNote(e.target.value)}
                placeholder={statut === "REJETE" ? "Pourquoi ce signalement est-il rejeté ?" : "Ex. : inspection prévue lundi"} />
            </label>
            <button disabled={occupe || statut === s.statut}
              className="rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50">
              Mettre à jour
            </button>
          </form>
        )}

        <ol className="mt-5 space-y-4 border-l-2 border-slate-100 pl-5">
          {historique.length === 0 && (
            <li className="text-sm text-slate-400">Créé le {formatDate(s.date_signalement)} (statut « Nouveau »).</li>
          )}
          {historique.map((h) => (
            <li key={h.id} className="relative">
              <span className="absolute -left-[27px] top-1 grid h-3.5 w-3.5 place-items-center rounded-full bg-emerald-500 ring-4 ring-white" />
              <div className="flex flex-wrap items-center gap-2">
                {h.ancien_label ? (
                  <>
                    <Badge code={h.ancien_statut} label={h.ancien_label} /><ArrowRight size={14} className="text-slate-400" />
                    <Badge code={h.nouveau_statut} label={h.nouveau_label} />
                  </>
                ) : (
                  <><span className="text-sm font-semibold text-slate-600">Signalement créé</span><Badge code={h.nouveau_statut} label={h.nouveau_label} /></>
                )}
              </div>
              {h.note && <p className="mt-1 text-sm text-slate-600">« {h.note} »</p>}
              <p className="mt-0.5 flex items-center gap-1 text-xs text-slate-400">
                <Clock size={12} /> {formatDate(h.date)}{h.auteur_nom && <> · {h.auteur_nom}</>}
              </p>
            </li>
          ))}
        </ol>
      </section>

      {/* ---------- commentaires ---------- */}
      <section className={carte}>
        <h2 className="flex items-center gap-2 text-lg font-extrabold text-slate-800">
          <MessageSquare size={18} /> Commentaires ({s.commentaires.length})
        </h2>
        <div className="mt-4 space-y-3">
          {s.commentaires.length === 0 && <p className="text-sm text-slate-400">Aucun commentaire pour le moment.</p>}
          {s.commentaires.map((c) => (
            <div key={c.id} className="rounded-2xl bg-slate-50 p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="text-sm font-bold text-slate-700">
                  {c.auteur_nom || "Compte supprimé"}
                  <span className="ml-2 text-xs font-normal text-slate-400">{formatDate(c.date_creation)}</span>
                </p>
                {c.peut_supprimer && (
                  <button aria-label="Supprimer le commentaire" disabled={occupe}
                    onClick={() => agir(() => api.delete(`/signalements/${id}/commentaires/${c.id}/`))}
                    className="text-slate-300 hover:text-rose-500"><X size={16} /></button>
                )}
              </div>
              <p className="mt-1 whitespace-pre-line text-slate-600">{c.texte}</p>
            </div>
          ))}
        </div>
        <form onSubmit={commenter} className="mt-4 flex gap-3">
          <textarea rows={2} className={champ} value={texte} onChange={(e) => setTexte(e.target.value)} placeholder="Ajouter un commentaire…" />
          <button disabled={occupe || !texte.trim()} aria-label="Envoyer le commentaire"
            className="self-end rounded-xl bg-emerald-600 p-3 text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50">
            <Send size={18} />
          </button>
        </form>
      </section>

      {/* ---------- photo agrandie ---------- */}
      {grande && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-900/80 p-4" onClick={() => setGrande(null)}>
          <button aria-label="Fermer" className="absolute right-5 top-5 text-white"><X size={28} /></button>
          <img src={grande.url} alt="Photo de preuve agrandie" onClick={(e) => e.stopPropagation()}
            className="max-h-[90vh] max-w-[95vw] rounded-2xl object-contain shadow-2xl" />
        </div>
      )}
    </div>
  );
}
