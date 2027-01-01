import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronUp, Loader2, RefreshCw, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "../api.js";
import Toast from "../components/Toast.jsx";
import { ORIGINES, bilanAnalyse, origineLigne, texteSynthese } from "../iaOrigine.js";
import {
  STATUTS_DEMANDE, chaineRequete, fmtDate, fmtNb, messageErreur,
} from "../iaConfig.js";
import {
  BadgeRisque, BandeauIA, BarreScore, BlocAnalyse, Carte, Chargement, EtatVide, Filtres, Liste, ListeSignaux,
  MentionIndicative, MessageErreur, classeBouton, classeBoutonSecondaire, classeChamp,
} from "../components/ia/ElementsIA.jsx";

function Ligne({ ligne, origine }) {
  const [ouvert, setOuvert] = useState(false);
  const a = ligne.analyse;
  // une analyse périmée (données modifiées) ne fournit jamais le niveau affiché : on montre les règles actuelles
  const actuelle = a && a.a_jour !== false ? a : null;
  const niveau = actuelle?.niveau || ligne.niveau_regles;
  const score = actuelle?.score ?? ligne.score_regles;
  return (
    <li className="rounded-2xl border border-black/5 bg-white p-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-bold text-slate-800">
            Demande n°{ligne.demande_id} <span className="font-normal text-slate-400">· {fmtDate(ligne.date_demande)} · {ligne.statut_label}</span>
          </p>
          <p className="truncate text-sm text-slate-500">
            {ligne.commerce.nom} · {ligne.commerce.gouvernorat}
            {ligne.commercant ? ` · ${ligne.commercant}` : ""}
          </p>
        </div>
        <span className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${ORIGINES[origine].badge}`}>{ORIGINES[origine].label}</span>
        <BadgeRisque niveau={niveau} titre={actuelle ? "Niveau retenu après analyse IA" : "Niveau selon les règles chiffrées (pas encore analysé par l'IA)"} />
        <BarreScore score={score} niveau={niveau} />
        <button type="button" onClick={() => setOuvert(!ouvert)} aria-expanded={ouvert}
          className="inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-bold text-[#75452f] hover:bg-amber-50">
          {ouvert ? <ChevronUp size={14} /> : <ChevronDown size={14} />} {ouvert ? "Masquer" : "Justifications"}
        </button>
        <Link to={`/intelligence/demandes/${ligne.demande_id}`} className="rounded-xl px-2.5 py-1.5 text-xs font-bold text-[#75452f] ring-1 ring-black/10 hover:bg-amber-50">
          Détail
        </Link>
      </div>

      <ul className="mt-2 space-y-0.5 text-xs text-slate-500">
        {ligne.produits.map((p) => (
          <li key={p.produit}>
            <b className="text-slate-700">{p.produit}</b> : {fmtNb(p.quantite)} demandés
            {p.plafond !== null ? ` · plafond ${fmtNb(p.plafond)}` : " · plafond inconnu ou invalide"}
            {p.ratio_plafond !== null && ` · ratio ${fmtNb(p.ratio_plafond)}`}
            {p.quantite_depassee > 0 && ` · dépassement de ${fmtNb(p.quantite_depassee)}`}
            {p.stock_commerce === null ? " · stock non déclaré" : ` · stock ${fmtNb(p.stock_commerce)}`}
          </li>
        ))}
      </ul>

      {ouvert && (
        <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
          {a ? <BlocAnalyse analyse={a} /> : (
            <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-500">Aucune analyse Gemini pour cette demande : seuls les signaux des règles chiffrées sont affichés.</p>
          )}
          <div>
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-400">Signaux détectés (règles chiffrées)</p>
            <ListeSignaux signaux={ligne.signaux} />
          </div>
          <Liste titre="Données manquantes" elements={ligne.donnees_manquantes} />
        </div>
      )}
    </li>
  );
}

export default function AnalyseComportements() {
  const [filtres, setFiltres] = useState({ statut: "EN_ATTENTE", produit: "", gouvernorat: "", niveau: "" });
  const [data, setData] = useState(null);
  const [resultat, setResultat] = useState(null); // dernière analyse Gemini lancée
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);
  const [analyse, setAnalyse] = useState(false);
  const [toast, setToast] = useState("");

  const charger = useCallback(() => {
    return api.get(`/ia/comportements/${chaineRequete(filtres)}`)
      .then((d) => { setData(d); setErreur(""); })
      .catch((e) => setErreur(messageErreur(e)))
      .finally(() => setChargement(false));
  }, [filtres]);

  useEffect(() => { charger(); }, [charger]);
  // Changer un filtre invalide la dernière analyse affichée et relance le chargement
  const changerFiltres = (f) => { setFiltres(f); setResultat(null); setChargement(true); };
  const actualiser = () => { setChargement(true); charger(); };
  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(t);
  }, [toast]);

  const lancer = async (forcer) => {
    setAnalyse(true);
    setErreur("");
    try {
      const r = await api.post("/ia/comportements/analyser/", { ...filtres, forcer });
      setResultat(r);
      await charger();
      if (r.ia_disponible && r.nb_nouvelles) setToast(`${r.nb_nouvelles} nouvelle(s) analyse(s) Gemini enregistrée(s).`);
    } catch (e) {
      setErreur(messageErreur(e));
    } finally {
      setAnalyse(false);
    }
  };

  const lignes = data?.lignes || [];
  const iaPrete = data?.ia?.configuree;
  const bilan = bilanAnalyse(resultat);
  const origines = Object.fromEntries((resultat?.lignes || []).map((l) => [l.demande_id, l.origine]));
  const synthese = texteSynthese(resultat);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-800"><ShieldAlert size={26} /> Analyse des comportements</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">
          Repérez les demandes potentiellement spéculatives : les règles chiffrées classent toutes les demandes, puis Gemini analyse et explique les plus suspectes
          (jusqu'à {data?.limite_lot ?? 10} par analyse).
        </p>
      </div>

      <BandeauIA ia={data?.ia} />
      {bilan && (
        <div role={bilan.type === "erreur" ? "alert" : "status"}
          className={`rounded-2xl p-3 text-sm ${{ erreur: "bg-rose-50 text-rose-700", partiel: "bg-amber-50 text-amber-800", cache: "bg-sky-50 text-sky-800", info: "bg-slate-50 text-slate-600", succes: "bg-teal-50 text-teal-800" }[bilan.type]}`}>
          <b>{bilan.titre}</b> — {bilan.texte}
          {resultat?.ia?.modele && bilan.type !== "info" && <span className="ml-1 text-xs opacity-70">(modèle {resultat.ia.modele})</span>}
        </div>
      )}
      <MessageErreur texte={erreur} onRetry={actualiser} />

      <Carte>
        <Filtres valeurs={filtres} onChange={changerFiltres} filtres={data?.filtres}
          extra={
            <label className="text-xs font-semibold text-slate-600">
              Statut
              <select className={`${classeChamp} mt-1 block`} value={filtres.statut} onChange={(e) => changerFiltres({ ...filtres, statut: e.target.value })}>
                {STATUTS_DEMANDE.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </label>
          } />
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => lancer(false)} disabled={analyse || chargement || !iaPrete || lignes.length === 0} className={classeBouton}>
            {analyse ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />} Analyser avec l'IA
          </button>
          <button type="button" onClick={() => lancer(true)} disabled={analyse || chargement || !iaPrete || lignes.length === 0} className={classeBoutonSecondaire}
            title="Ignore les analyses déjà enregistrées (consomme du quota Gemini)">
            <RefreshCw size={16} /> Relancer sans mémoire
          </button>
        </div>
        {analyse && <p className="mt-3 text-sm text-slate-500" role="status">Analyse en cours, cela peut prendre quelques secondes…</p>}
      </Carte>

      {resultat?.ia_disponible && resultat.nb_demandes > 0 && (
        <Carte titre="Synthèse de l'analyse IA">
          <p className={`text-sm leading-relaxed ${resultat.synthese ? "text-slate-700" : "italic text-slate-400"}`}>{synthese}</p>
          <div className="mt-4"><Liste titre="Recommandations générales" elements={resultat.recommandations_globales} /></div>
        </Carte>
      )}

      {chargement && !data ? <Chargement texte="Évaluation des demandes…" /> : lignes.length === 0 ? (
        <EtatVide titre="Aucune demande à afficher" texte="Aucune demande ne correspond à ces filtres." />
      ) : (
        <>
          <p className="text-sm text-slate-500">{data.total} demande(s) classée(s) par niveau de risque{data.total > lignes.length ? ` — les ${lignes.length} premières sont affichées` : ""}.</p>
          <ul className="space-y-3" aria-busy={analyse}>{lignes.map((l) => <Ligne key={l.demande_id} ligne={l} origine={origineLigne(l, origines)} />)}</ul>
        </>
      )}

      <MentionIndicative />
      <Toast message={toast} />
    </div>
  );
}
