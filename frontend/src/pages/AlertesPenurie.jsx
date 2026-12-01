import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, Check, Clock, Download, Gauge, Plus, RefreshCw } from "lucide-react";
import { api } from "../api.js";
import { NIVEAUX, ORDRE, fmtNombre } from "../niveaux.js";
import { telechargerCsv } from "../exportCsv.js";

// Jauge : stock utilisable (transparent), stock dans 30 jours (plein) et seuil critique (trait noir)
function Jauge({ alerte }) {
  const { seuil_critique: seuil, stock_utilisable: u, stock_projete: p, niveau } = alerte;
  const max = Math.max(seuil * 2, u, 1);
  const pct = (v) => Math.min(100, (v / max) * 100);
  const couleur = NIVEAUX[niveau].barre;

  return (
    <div className="mt-5">
      <div className="relative h-4 rounded-full bg-slate-200">
        <div className={`absolute inset-y-0 left-0 rounded-full opacity-40 ${couleur}`} style={{ width: `${pct(u)}%` }} />
        <div className={`absolute inset-y-0 left-0 rounded-full ${couleur}`} style={{ width: `${pct(p)}%` }} />
        <div className="absolute -bottom-1 -top-1 w-0.5 rounded bg-slate-800" style={{ left: `${pct(seuil)}%` }} />
      </div>
      <div className="relative mt-2 h-4 text-xs font-semibold text-slate-500">
        <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${pct(seuil)}%` }}>
          Seuil critique · {fmtNombre(seuil)}
        </span>
      </div>
    </div>
  );
}

const Chiffre = ({ label, valeur, fort }) => (
  <div className="rounded-2xl bg-slate-50 px-4 py-3">
    <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</p>
    <p className={`mt-0.5 text-lg font-extrabold ${fort ? "text-slate-800" : "text-slate-600"}`}>{fmtNombre(valeur)}</p>
  </div>
);

export default function AlertesPenurie() {
  const [data, setData] = useState(null);
  const [erreur, setErreur] = useState("");
  const [filtre, setFiltre] = useState("");
  const [majA, setMajA] = useState(null);

  const charger = useCallback(
    () =>
      api
        .get("/ressources/alertes/")
        .then((d) => {
          setData(d);
          setMajA(new Date());
          setErreur("");
        })
        .catch(() => setErreur("Impossible de charger les alertes.")),
    []
  );

  // Suivi en temps réel : rechargement automatique toutes les 10 secondes
  useEffect(() => {
    charger();
    const minuteur = setInterval(charger, 10000);
    return () => clearInterval(minuteur);
  }, [charger]);

  const alertes = data ? data.alertes.filter((a) => !filtre || a.niveau === filtre) : [];

  // Exporte les alertes affichées (le filtre par niveau est respecté)
  const exporter = () =>
    telechargerCsv(
      "alertes-penurie",
      [
        ["Type de ressource", (a) => a.type_ressource],
        ["Niveau", (a) => a.niveau_label],
        ["Nature", (a) => a.nature_label],
        ["Stock enregistré", (a) => a.stock_enregistre],
        ["Stock utilisable", (a) => a.stock_utilisable],
        [`Stock dans ${data.horizon_jours} jours`, (a) => a.stock_projete],
        ["Seuil critique", (a) => a.seuil_critique],
        ["Répartition par centre", (a) => a.centres.map((c) => `${c.centre_nom} : ${c.quantite}`).join(" | ")],
        ["Lots bientôt périmés", (a) => a.lots_a_risque.map((l) => `${l.id_lot} (J-${l.jours_restants})`).join(" | ")],
        ["Message", (a) => a.message],
      ],
      alertes
    );

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Alertes de <em>pénurie</em></h1>
          <p className="text-slate-500">Suivi des stocks globaux, tous centres confondus, comparés aux seuils critiques.</p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button onClick={charger} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50">
            <RefreshCw size={14} /> Actualiser
          </button>
          <button
            onClick={exporter}
            disabled={!data || alertes.length === 0}
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            <Download size={14} /> Exporter en CSV
          </button>
          <Link to="/ressources/seuils" className="btn-primary inline-flex items-center gap-2">
            <Gauge size={18} /> Gérer les seuils
          </Link>
        </div>
      </div>

      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {!data && !erreur && <p className="mt-10 text-center text-slate-400">Chargement…</p>}

      {data && (
        <>
          {/* ===== Résumé par niveau (cliquable pour filtrer) ===== */}
          <div className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
            {ORDRE.map((niveau) => {
              const n = NIVEAUX[niveau];
              const actif = filtre === niveau;
              return (
                <button
                  key={niveau}
                  onClick={() => setFiltre(actif ? "" : niveau)}
                  className={`card p-5 text-left ${actif ? "ring-2 ring-emerald-500" : ""}`}
                >
                  <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                    <span className={`h-2.5 w-2.5 rounded-full ${n.point}`} /> {n.label}
                  </p>
                  <p className="mt-1 font-serif text-3xl font-bold text-slate-800">{data.resume[niveau]}</p>
                  <p className="text-xs text-slate-400">alerte{data.resume[niveau] > 1 ? "s" : ""}</p>
                </button>
              );
            })}
          </div>

          {majA && (
            <p className="mt-3 flex items-center gap-2 text-xs text-slate-400">
              <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
              Mise à jour automatique · dernière actualisation à {majA.toLocaleTimeString("fr-FR")}
            </p>
          )}

          {/* ===== Types de ressource sans seuil : ils ne sont pas surveillés ===== */}
          {data.types_sans_seuil.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-amber-100 p-4 text-sm text-amber-700">
              <p className="flex items-start gap-2">
                <AlertTriangle size={16} className="mt-0.5 shrink-0" />
                <span>
                  <strong>{data.types_sans_seuil.length} type{data.types_sans_seuil.length > 1 ? "s" : ""} de ressource sans seuil</strong>,
                  donc non surveillé{data.types_sans_seuil.length > 1 ? "s" : ""} : {data.types_sans_seuil.join(", ")}.
                </span>
              </p>
              <Link to="/ressources/seuils" className="font-bold underline">Définir les seuils</Link>
            </div>
          )}

          {/* ===== Liste des alertes ===== */}
          <div className="mt-6 space-y-5">
            {data.nb_seuils === 0 ? (
              <div className="card p-10 text-center">
                <p className="text-lg font-bold text-slate-800">Aucun seuil critique défini</p>
                <p className="mt-1 text-slate-500">Sans seuil, aucune alerte ne peut être générée.</p>
                <Link to="/ressources/seuils" className="btn-primary mt-5 inline-flex items-center gap-2">
                  <Gauge size={18} /> Définir les seuils
                </Link>
              </div>
            ) : data.alertes.length === 0 ? (
              <div className="card flex items-center gap-4 p-8">
                <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-emerald-100 text-emerald-700">
                  <Check size={24} />
                </span>
                <div>
                  <p className="text-lg font-bold text-slate-800">Aucune alerte de pénurie</p>
                  <p className="text-slate-500">Tous les types de ressource surveillés sont bien au-dessus de leur seuil critique.</p>
                </div>
              </div>
            ) : alertes.length === 0 ? (
              <p className="p-10 text-center text-slate-400">Aucune alerte à ce niveau.</p>
            ) : (
              alertes.map((a) => {
                const n = NIVEAUX[a.niveau];
                return (
                  <article key={a.type_ressource} className="card relative overflow-hidden p-6 pl-8">
                    <span className={`absolute inset-y-0 left-0 w-2 ${n.barre}`} />

                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className={`rounded-full px-3 py-1 text-xs font-bold ${n.badge}`}>{n.label}</span>
                          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-bold text-slate-600">{a.nature_label}</span>
                        </div>
                        <h2 className="mt-3 text-2xl font-extrabold text-slate-800">{a.type_ressource}</h2>
                      </div>
                      <Link to="/ressources/nouveau" className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-sm font-semibold text-slate-600 hover:bg-slate-50">
                        <Plus size={14} /> Ajouter un lot
                      </Link>
                    </div>

                    <p className="mt-2 text-slate-600">{a.message}</p>

                    <Jauge alerte={a} />

                    <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
                      <Chiffre label="Stock enregistré" valeur={a.stock_enregistre} />
                      <Chiffre label="Stock utilisable" valeur={a.stock_utilisable} fort />
                      <Chiffre label={`Dans ${data.horizon_jours} jours`} valeur={a.stock_projete} fort />
                      <Chiffre label="Seuil critique" valeur={a.seuil_critique} />
                    </div>

                    {a.centres.length > 0 && (
                      <div className="mt-4 flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Où est le stock</span>
                        {a.centres.map((c) => (
                          <span key={c.centre_nom} className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
                            {c.centre_nom} · {fmtNombre(c.quantite)}
                          </span>
                        ))}
                      </div>
                    )}

                    {a.lots_a_risque.length > 0 && (
                      <div className="mt-3 flex flex-wrap items-center gap-2">
                        <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Bientôt périmés</span>
                        {a.lots_a_risque.map((l) => (
                          <span key={l.id_lot} className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-700">
                            <Clock size={12} />
                            {l.id_lot} · {fmtNombre(l.quantite)} · {l.jours_restants === 0 ? "aujourd'hui" : `J-${l.jours_restants}`}
                          </span>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })
            )}
          </div>

          {/* ===== Méthode de calcul : transparente, sans IA ===== */}
          <details className="card mt-8 p-6">
            <summary className="cursor-pointer text-lg font-bold text-slate-800">Comment les alertes sont-elles calculées ?</summary>
            <p className="mt-3 text-sm text-slate-500">
              Ces alertes reposent sur des règles métier chiffrées et vérifiables, pas sur un modèle d'intelligence artificielle.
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