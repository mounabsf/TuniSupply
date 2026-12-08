import { useState } from "react";
import { Link } from "react-router-dom";
import {
  CalendarX, Check, ChevronDown, Eye, HelpCircle, Image as ImageIcon, Link2, MapPin, MessageSquare, Package,
  Pencil, Tag, Trash2, X,
} from "lucide-react";
import { api } from "../api.js";
import { LIEES_ACTIVE, STATUTS, STATUT_BADGES, TYPE_BADGES, formatDate } from "../anomaliesConfig.js";

const TYPE_ICONES = { PRIX_ABUSIF: Tag, STOCKAGE_EXCESSIF: Package, PRODUIT_PERIME: CalendarX, AUTRE: HelpCircle };
const ETAPES = [["NOUVEAU", "Nouveau"], ["EN_COURS", "En cours"], ["RESOLU", "Résolu"]];

// Parcours du signalement : Nouveau → En cours → Résolu (ou « Rejeté » en rouge).
function Parcours({ statut }) {
  if (statut === "REJETE") {
    return <span className="inline-flex items-center gap-1 text-xs font-bold text-slate-500"><X size={14} /> Rejeté</span>;
  }
  const actuel = ETAPES.findIndex(([c]) => c === statut);
  return (
    <div className="flex items-center" aria-label={`Étape : ${ETAPES[actuel][1]}`}>
      {ETAPES.map(([code, label], i) => (
        <div key={code} className="flex items-center" title={label}>
          <span className={`grid h-5 w-5 place-items-center rounded-full text-white transition-all duration-500 ${
            i <= actuel ? "bg-teal-600" : "bg-slate-200"} ${i === actuel ? "scale-110 ring-4 ring-teal-600/15" : ""}`}>
            {i < actuel ? <Check size={11} strokeWidth={3} /> : <span className="h-1.5 w-1.5 rounded-full bg-white" />}
          </span>
          {i < ETAPES.length - 1 && <span className={`h-0.5 w-6 transition-all duration-500 ${i < actuel ? "bg-teal-600" : "bg-slate-200"}`} />}
        </div>
      ))}
    </div>
  );
}

// Carte d'un signalement : cliquable, elle se déploie pour montrer photos, derniers échanges et actions rapides.
export default function CarteSignalement({ s, indice, onSupprimer, onChange }) {
  const [ouvert, setOuvert] = useState(false);
  const [detail, setDetail] = useState(null);
  const [rejet, setRejet] = useState(false);   // zone de saisie du motif de rejet
  const [motif, setMotif] = useState("");
  const [erreur, setErreur] = useState("");
  const Icone = TYPE_ICONES[s.type_anomalie] || HelpCircle;

  const charger = () => api.get(`/signalements/${s.id}/`).then(setDetail).catch(() => setDetail(false));
  const basculer = () => {
    if (!ouvert && detail === null) charger();
    setOuvert((o) => !o);
  };

  const changerStatut = async (statut, note = "") => {
    setErreur("");
    try {
      await api.post(`/signalements/${s.id}/statut/`, { statut, note });
      setRejet(false);
      setMotif("");
      charger();
      onChange();
    } catch (e) {
      setErreur(e.note?.[0] || e.detail || "Changement impossible.");
    }
  };

  const lien = "inline-flex items-center gap-1 font-semibold text-teal-600 hover:underline";
  return (
    <article style={{ animationDelay: `${Math.min(indice, 8) * 60}ms` }}
      className={`anim-fade-up group rounded-3xl border-l-4 border-teal-600 bg-white shadow-lg shadow-slate-200/60 transition duration-300 hover:-translate-y-0.5 hover:shadow-xl ${ouvert ? "ring-1 ring-teal-600/20" : ""}`}>
      <div role="button" tabIndex={0} aria-expanded={ouvert} onClick={basculer}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), basculer())}
        className="flex cursor-pointer gap-4 p-5 outline-none focus-visible:ring-2 focus-visible:ring-teal-600/40 sm:p-6">
        <span className={`grid h-12 w-12 shrink-0 place-items-center rounded-2xl transition duration-300 group-hover:rotate-6 group-hover:scale-110 ${TYPE_BADGES[s.type_anomalie]}`}>
          <Icone size={22} />
        </span>

        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Signalement #{s.id} · {s.type_label}</p>
              <h3 className="text-lg font-bold text-teal-600">{s.commerce_nom || "Commerce non précisé"}</h3>
              {s.zone_nom && <p className="flex items-center gap-1 text-sm text-slate-500"><MapPin size={14} /> {s.zone_nom} · {s.gouvernorat}</p>}
            </div>
            <div className="flex flex-col items-end gap-2">
              <span className={`rounded-full px-3 py-1 text-xs font-bold ${STATUT_BADGES[s.statut]}`}>{s.statut_label}</span>
              <Parcours statut={s.statut} />
            </div>
          </div>

          <p className={`mt-3 text-slate-600 ${ouvert ? "" : "line-clamp-2"}`}>{s.description}</p>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-slate-400">
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <span>{formatDate(s.date_signalement)}{s.inspecteur_nom && <> · par {s.inspecteur_nom}</>}</span>
              <span className="inline-flex items-center gap-1" title="Photos de preuve"><ImageIcon size={14} /> {s.nb_photos}</span>
              <span className="inline-flex items-center gap-1" title="Commentaires"><MessageSquare size={14} /> {s.nb_commentaires}</span>
            </span>
            <span className="inline-flex items-center gap-1 text-xs font-semibold text-teal-600">
              {ouvert ? "Réduire" : "Voir plus"}
              <ChevronDown size={16} className={`transition-transform duration-300 ${ouvert ? "rotate-180" : ""}`} />
            </span>
          </div>
        </div>
      </div>

      {/* ----- partie dépliable ----- */}
      <div className={`grid transition-all duration-500 ease-out ${ouvert ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="space-y-4 border-t border-slate-100 px-5 pb-5 pt-4 sm:px-6 sm:pl-[88px]">
            {detail === null && <div className="h-16 animate-pulse rounded-2xl bg-slate-100" />}
            {detail === false && <p className="text-sm text-rose-600">Impossible de charger le détail.</p>}

            {detail && (
              <>
                {detail.photos.length > 0 && (
                  <div className="flex flex-wrap gap-2">
                    {detail.photos.map((ph) => (
                      <a key={ph.id} href={ph.url} target="_blank" rel="noreferrer" className="block h-20 w-20 overflow-hidden rounded-xl border border-slate-200 transition hover:scale-105 hover:shadow-lg">
                        <img src={ph.url} alt="Photo de preuve" loading="lazy" className="h-full w-full object-cover" />
                      </a>
                    ))}
                  </div>
                )}

                {detail.commentaires.length > 0 && (
                  <div className="space-y-2">
                    {detail.commentaires.slice(-2).map((c) => (
                      <div key={c.id} className="rounded-2xl bg-slate-50 px-4 py-2.5 text-sm">
                        <p className="font-bold text-slate-700">{c.auteur_nom || "Compte supprimé"} <span className="text-xs font-normal text-slate-400">{formatDate(c.date_creation)}</span></p>
                        <p className="text-slate-600">{c.texte}</p>
                      </div>
                    ))}
                    {detail.commentaires.length > 2 && <p className="text-xs text-slate-400">+ {detail.commentaires.length - 2} autre(s) commentaire(s) dans le détail</p>}
                  </div>
                )}

                {detail.peut_traiter && (
                  <div>
                    <p className="mb-1.5 text-xs font-bold uppercase tracking-wide text-slate-400">Changer le statut</p>
                    <div className="flex flex-wrap gap-2">
                      {STATUTS.map(([code, label]) => (
                        <button key={code} disabled={code === detail.statut}
                          onClick={() => (code === "REJETE" ? setRejet((r) => !r) : changerStatut(code))}
                          className={`rounded-full px-3.5 py-1.5 text-sm font-semibold transition ${
                            code === detail.statut ? `${STATUT_BADGES[code]} cursor-default ring-2 ring-teal-600/40`
                            : "bg-slate-100 text-slate-500 hover:-translate-y-0.5 hover:bg-teal-600 hover:text-white hover:shadow-md"}`}>
                          {label}
                        </button>
                      ))}
                    </div>
                    {rejet && (
                      <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); changerStatut("REJETE", motif); }}>
                        <input autoFocus value={motif} onChange={(e) => setMotif(e.target.value)} maxLength={500} placeholder="Motif du rejet (obligatoire)"
                          className="min-w-0 flex-1 rounded-xl border border-slate-200 px-3 py-2 text-sm outline-none focus:border-teal-600 focus:ring-4 focus:ring-teal-600/10" />
                        <button className="rounded-xl bg-teal-600 px-4 py-2 text-sm font-semibold text-white hover:bg-teal-700">Rejeter</button>
                      </form>
                    )}
                    {erreur && <p className="mt-2 text-sm text-rose-600">{erreur}</p>}
                  </div>
                )}
              </>
            )}

            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
              <Link to={`/anomalies/${s.id}`} className={lien}><Eye size={15} /> Détails</Link>
              {LIEES_ACTIVE && <Link to={`/anomalies/liees/${s.id}`} className={lien}><Link2 size={15} /> Anomalies liées</Link>}
              {s.peut_modifier && (
                <>
                  <Link to={`/anomalies/${s.id}/modifier`} className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 font-semibold text-slate-600 hover:bg-slate-50"><Pencil size={14} /> Modifier</Link>
                  <button onClick={() => onSupprimer(s)} className="inline-flex items-center gap-1 rounded-xl bg-rose-50 px-3 py-1.5 font-semibold text-rose-600 hover:bg-rose-100"><Trash2 size={14} /> Supprimer</button>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </article>
  );
}
