import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Loader2, RefreshCw, Sparkles } from "lucide-react";
import { api } from "../api.js";
import Toast from "../components/Toast.jsx";
import { TYPES_ANOMALIE, fmtDate, fmtNb, messageErreur } from "../iaConfig.js";
import {
  BadgeRisque, BandeauIA, BarreScore, BlocAnalyse, Carte, Chargement, Liste, ListeSignaux, MentionIndicative,
  MessageErreur, classeBouton, classeBoutonSecondaire,
} from "../components/ia/ElementsIA.jsx";

export default function AnalyseDemande() {
  const { id } = useParams();
  const [data, setData] = useState(null);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);
  const [analyse, setAnalyse] = useState(false);
  const [toast, setToast] = useState("");

  const charger = useCallback(() => {
    return api.get(`/ia/demandes/${id}/analyse/`)
      .then((d) => { setData(d); setErreur(""); })
      .catch((e) => { setData(null); setErreur(messageErreur(e)); })
      .finally(() => setChargement(false));
  }, [id]);

  useEffect(() => { charger(); }, [charger]);
  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const lancer = async (forcer) => {
    setAnalyse(true);
    setErreur("");
    try {
      const r = await api.post(`/ia/demandes/${id}/analyse/`, { forcer });
      setData(r);
      if (r.ia_disponible) setToast(r.depuis_cache ? "Analyse récente déjà enregistrée." : "Analyse terminée.");
    } catch (e) {
      setErreur(messageErreur(e));
    } finally {
      setAnalyse(false);
    }
  };

  const retour = (
    <Link to="/intelligence/comportements" className="inline-flex items-center gap-1 text-sm font-semibold text-[#75452f] hover:underline">
      <ArrowLeft size={14} /> Comportements suspects
    </Link>
  );

  if (chargement && !data) return <div className="space-y-4">{retour}<Chargement texte="Chargement de la demande…" /></div>;
  if (!data) return <div className="space-y-4">{retour}<MessageErreur texte={erreur || "Demande introuvable."} onRetry={() => { setChargement(true); charger(); }} /></div>;

  const { demande, indicateurs: ind } = data;
  const niveau = data.analyse?.niveau || ind.niveau_regles;
  const score = data.analyse?.score ?? ind.score_regles;
  const hist = ind.historique || {};

  return (
    <div className="space-y-5">
      {retour}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-800">Analyse de la demande n°{demande.id}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {demande.commerce.nom} · {demande.commerce.gouvernorat} · {fmtDate(demande.date_demande)} · {demande.statut_label}
          </p>
          {demande.commercant && <p className="text-sm text-slate-500">Commerçant : {demande.commercant} — {demande.commerce.adresse}</p>}
        </div>
        <div className="flex flex-col items-end gap-2">
          <BadgeRisque niveau={niveau} />
          <BarreScore score={score} niveau={niveau} />
        </div>
      </div>

      <BandeauIA ia={data.ia} erreur={data.erreur} />
      <MessageErreur texte={erreur} />

      <Carte titre="Produits demandés">
        {ind.lignes.length === 0 ? <p className="text-sm text-slate-400">Cette demande ne contient aucune ligne de produit.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-400">
                <tr><th className="py-2">Produit</th><th>Quantité</th><th>Plafond officiel</th><th>Ratio</th><th>Stock du commerce</th><th>Stock central</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {ind.lignes.map((l) => (
                  <tr key={l.produit}>
                    <td className="py-2.5 font-semibold text-slate-700">{l.produit}</td>
                    <td>{fmtNb(l.quantite_demandee)}</td>
                    <td>{l.plafond === null ? <span className="text-slate-400">non défini</span> : fmtNb(l.plafond)}</td>
                    <td className={l.ratio_plafond > 1 ? "font-bold text-rose-600" : ""}>{l.ratio_plafond === null ? "—" : `× ${fmtNb(l.ratio_plafond)}`}</td>
                    <td>{l.stock_commerce === null ? <span className="text-slate-400">non déclaré</span> : fmtNb(l.stock_commerce)}</td>
                    <td>{l.stock_central_disponible === null ? <span className="text-slate-400">inconnu</span> : fmtNb(l.stock_central_disponible)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-xs text-slate-500">
          Historique du commerce : {hist.demandes_14j} demande(s) sur 14 jours, {hist.demandes_90j} sur 90 jours ;{" "}
          {Object.keys(hist.anomalies_90j || {}).length
            ? `signalements : ${Object.entries(hist.anomalies_90j).map(([t, n]) => `${TYPES_ANOMALIE[t] || t} ×${n}`).join(", ")}.`
            : "aucun signalement d'anomalie sur 90 jours."}
        </p>
      </Carte>

      <Carte titre="Signaux détectés (règles chiffrées)">
        <ListeSignaux signaux={ind.signaux} />
        <div className="mt-4"><Liste titre="Données manquantes" elements={ind.donnees_manquantes} /></div>
      </Carte>

      <Carte titre="Analyse intelligente (Gemini)">
        <div className="mb-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => lancer(false)} disabled={analyse || !data.ia.configuree} className={classeBouton}>
            {analyse ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
            {data.analyse ? "Mettre à jour l'analyse" : "Analyser avec l'IA"}
          </button>
          {data.analyse && (
            <button type="button" onClick={() => lancer(true)} disabled={analyse || !data.ia.configuree} className={classeBoutonSecondaire}
              title="Ignore l'analyse enregistrée (consomme du quota Gemini)">
              <RefreshCw size={16} /> Relancer sans mémoire
            </button>
          )}
        </div>
        {analyse && <p className="mb-3 text-sm text-slate-500" role="status">Analyse en cours…</p>}
        {data.analyse ? <BlocAnalyse analyse={data.analyse} /> : (
          <p className="text-sm text-slate-500">Aucune analyse IA enregistrée pour cette demande. Seuls les indicateurs chiffrés ci-dessus sont disponibles.</p>
        )}
      </Carte>

      <MentionIndicative />
      <Toast message={toast} />
    </div>
  );
}
