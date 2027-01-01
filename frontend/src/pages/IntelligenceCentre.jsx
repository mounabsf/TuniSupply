import { useCallback, useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { Brain, MapPinned, RefreshCw, ShieldAlert, ShieldQuestion } from "lucide-react";
import { api } from "../api.js";
import { useAuth } from "../auth/context.js";
import {
  NIVEAUX_IA, ORDRE_NIVEAUX, TYPES_ANALYSE, chaineRequete, fmtDate, messageErreur,
} from "../iaConfig.js";
import {
  BadgeRisque, BandeauIA, BarreScore, Carte, Chargement, EtatVide, Filtres, Kpi, MentionIndicative,
  MessageErreur, classeBoutonSecondaire, classeChamp,
} from "../components/ia/ElementsIA.jsx";

function Repartition({ titre, valeurs, vide }) {
  const total = ORDRE_NIVEAUX.reduce((s, n) => s + (valeurs?.[n] || 0), 0);
  return (
    <Carte titre={titre}>
      {total === 0 ? (
        <p className="text-sm text-slate-400">{vide}</p>
      ) : (
        <ul className="space-y-3">
          {ORDRE_NIVEAUX.map((n) => {
            const nb = valeurs[n] || 0;
            return (
              <li key={n}>
                <div className="flex justify-between text-sm">
                  <span className="font-semibold text-slate-700">{NIVEAUX_IA[n].label}</span>
                  <span className="text-slate-500">{nb} ({Math.round((nb / total) * 100)} %)</span>
                </div>
                <div className="mt-1 h-2.5 rounded-full bg-slate-100">
                  <div className={`h-full rounded-full ${NIVEAUX_IA[n].barre}`} style={{ width: `${(nb / total) * 100}%` }} />
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Carte>
  );
}

export default function IntelligenceCentre() {
  const { user } = useAuth();
  const [filtres, setFiltres] = useState({ produit: "", gouvernorat: "", niveau: "", type: "" });
  const [synthese, setSynthese] = useState(null);
  const [historique, setHistorique] = useState(null);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);

  const charger = useCallback(() => {
    const commun = { produit: filtres.produit, gouvernorat: filtres.gouvernorat };
    return Promise.all([
      api.get(`/ia/synthese/${chaineRequete(commun)}`),
      api.get(`/ia/historique/${chaineRequete({ ...commun, niveau: filtres.niveau, type: filtres.type, limite: 50 })}`),
    ])
      .then(([s, h]) => { setSynthese(s); setHistorique(h); setErreur(""); })
      .catch((e) => setErreur(messageErreur(e)))
      .finally(() => setChargement(false));
  }, [filtres]);

  useEffect(() => { charger(); }, [charger]);
  const changerFiltres = (f) => { setFiltres(f); setChargement(true); };
  const actualiser = () => { setChargement(true); charger(); };

  // Le logisticien n'a accès qu'au risque de pénurie
  if (user?.role === "LOGISTICIEN") return <Navigate to="/intelligence/penurie" replace />;

  const peutComportements = ["ADMIN", "INSPECTEUR"].includes(user?.role);
  const filtresOptions = synthese?.filtres || historique?.filtres;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-800"><Brain size={26} /> Centre d'analyse IA</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Vue d'ensemble des analyses assistées par Gemini. Les chiffres proviennent des données réelles de la plateforme ; l'IA ne fait que les interpréter.
          </p>
        </div>
        <button type="button" onClick={actualiser} disabled={chargement} className={classeBoutonSecondaire}>
          <RefreshCw size={16} className={chargement ? "animate-spin" : ""} /> Actualiser
        </button>
      </div>

      <BandeauIA ia={synthese?.ia} />
      <MessageErreur texte={erreur} onRetry={actualiser} />

      <Carte>
        <Filtres valeurs={filtres} onChange={changerFiltres} filtres={filtresOptions}
          extra={
            <label className="text-xs font-semibold text-slate-600">
              Type d'analyse
              <select className={`${classeChamp} mt-1 block`} value={filtres.type}
                onChange={(e) => changerFiltres({ ...filtres, type: e.target.value })}>
                <option value="">Tous</option>
                {Object.entries(TYPES_ANALYSE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
          } />
        <p className="mt-2 text-xs text-slate-400">Produit et gouvernorat s'appliquent aux indicateurs et à l'historique ; type et niveau à l'historique.</p>
      </Carte>

      {chargement && !synthese ? <Chargement texte="Chargement de la synthèse…" /> : synthese && (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Kpi label="Demandes en attente" valeur={synthese.demandes_en_attente} />
            <Kpi label="Demandes à risque" valeur={synthese.demandes_a_risque} note="niveau moyen, élevé ou critique (règles)" />
            <Kpi label="Analysées par l'IA" valeur={synthese.demandes_analysees_ia} note={`${synthese.analyses_total} analyse(s) au total`} />
            <Kpi label="Régions à risque" valeur={synthese.regions_a_risque} note={`${synthese.couples_a_risque} couple(s) produit/région`} />
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <Repartition titre="Risque des demandes en attente (règles chiffrées)" valeurs={synthese.repartition_regles} vide="Aucune demande en attente." />
            <Repartition titre="Niveaux des analyses IA enregistrées" valeurs={synthese.repartition_analyses_ia} vide="Aucune analyse IA enregistrée pour le moment." />
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {peutComportements && (
              <Link to="/intelligence/comportements" className="flex items-center gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-black/5 hover:ring-[#75452f]/40">
                <ShieldAlert className="text-[#75452f]" /> <span><b className="block text-slate-800">Comportements suspects</b><span className="text-xs text-slate-500">Détecter les demandes potentiellement spéculatives</span></span>
              </Link>
            )}
            <Link to="/intelligence/penurie" className="flex items-center gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-black/5 hover:ring-[#75452f]/40">
              <MapPinned className="text-[#75452f]" /> <span><b className="block text-slate-800">Risque de pénurie</b><span className="text-xs text-slate-500">Carte et évaluation par gouvernorat</span></span>
            </Link>
          </div>
        </>
      )}

      <Carte titre="Historique des analyses" droite={historique && <span className="text-xs text-slate-400">{historique.total} analyse(s)</span>}>
        {chargement && !historique ? <Chargement /> : !historique || historique.analyses.length === 0 ? (
          <EtatVide titre="Aucune analyse enregistrée" texte="Lancez une analyse depuis « Comportements suspects », « Risque de pénurie » ou le détail d'une demande." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-400">
                <tr><th className="py-2">Date</th><th>Type</th><th>Sujet</th><th>Risque</th><th>Score</th><th /></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {historique.analyses.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2.5 text-slate-500">{fmtDate(a.cree_le)}</td>
                    <td className="font-semibold text-slate-700">{TYPES_ANALYSE[a.type]}</td>
                    <td className="text-slate-600">{[a.produit, a.gouvernorat].filter(Boolean).join(" · ") || (a.demande_id ? `Demande n°${a.demande_id}` : "—")}</td>
                    <td><BadgeRisque niveau={a.niveau} /></td>
                    <td><BarreScore score={a.score} niveau={a.niveau} /></td>
                    <td className="text-right">
                      {a.demande_id && ["ADMIN", "INSPECTEUR", "GROSSISTE"].includes(user?.role) && (
                        <Link to={`/intelligence/demandes/${a.demande_id}`} className="text-xs font-bold text-[#75452f] hover:underline">Détail</Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Carte>

      <MentionIndicative />
      {synthese?.derniere_analyse && <p className="flex items-center gap-1 text-xs text-slate-400"><ShieldQuestion size={12} /> Dernière analyse : {fmtDate(synthese.derniere_analyse)}</p>}
    </div>
  );
}
