import { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Loader2, MapPinned, RefreshCw, Sparkles } from "lucide-react";
import { api } from "../api.js";
import Toast from "../components/Toast.jsx";
import CartePenurie from "../components/ia/CartePenurie.jsx";
import { chaineRequete, fmtNb, messageErreur } from "../iaConfig.js";
import {
  BadgeRisque, BandeauIA, BarreScore, BlocAnalyse, Carte, Chargement, EtatVide, Filtres, Liste, ListeSignaux,
  MentionIndicative, MessageErreur, classeBouton, classeBoutonSecondaire,
} from "../components/ia/ElementsIA.jsx";

const Donnee = ({ label, valeur }) => (
  <div className="rounded-xl bg-slate-50 px-3 py-2">
    <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{label}</p>
    <p className="text-sm font-bold text-slate-700">{valeur}</p>
  </div>
);

function Cellule({ cellule: c }) {
  const [ouvert, setOuvert] = useState(false);
  const a = c.analyse;
  const niveau = a?.niveau || c.niveau_regles;
  return (
    <li className="rounded-2xl border border-black/5 bg-white p-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="font-bold text-slate-800">{c.produit} <span className="font-normal text-slate-400">· {c.gouvernorat}</span></p>
          <p className="text-xs text-slate-500">
            {c.nb_demandes_en_attente} demande(s) en attente ({fmtNb(c.demande_en_attente)}) · {c.nb_commerces_avec_stock}/{c.nb_commerces_gouvernorat} commerce(s) avec stock déclaré
          </p>
        </div>
        <BadgeRisque niveau={niveau} titre={a ? "Niveau retenu après interprétation IA" : "Niveau selon les règles chiffrées"} />
        <BarreScore score={a?.score ?? c.score_regles} niveau={niveau} />
        <button type="button" onClick={() => setOuvert(!ouvert)} aria-expanded={ouvert}
          className="inline-flex items-center gap-1 rounded-xl px-2.5 py-1.5 text-xs font-bold text-[#75452f] hover:bg-amber-50">
          {ouvert ? <ChevronUp size={14} /> : <ChevronDown size={14} />} {ouvert ? "Masquer" : "Détails"}
        </button>
      </div>
      {ouvert && (
        <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Donnee label="Stock des commerces" valeur={fmtNb(c.stock_commerces)} />
            <Donnee label="Commerces en stock critique" valeur={`${c.nb_commerces_stock_critique}/${c.nb_commerces_avec_stock}`} />
            <Donnee label="Stock central (national)" valeur={c.stock_central_disponible === null ? "inconnu" : fmtNb(c.stock_central_disponible)} />
            <Donnee label="Couverture centrale" valeur={c.couverture_centrale === null ? "non calculable" : `${fmtNb(c.couverture_centrale * 100)} %`} />
          </div>
          {a && <BlocAnalyse analyse={a} />}
          <div>
            <p className="mb-2 text-xs font-bold uppercase tracking-wide text-slate-400">Signaux détectés (règles chiffrées)</p>
            <ListeSignaux signaux={c.signaux} />
          </div>
          <Liste titre="Données manquantes" elements={c.donnees_manquantes} />
        </div>
      )}
    </li>
  );
}

export default function RisquePenurie() {
  const [filtres, setFiltres] = useState({ produit: "", gouvernorat: "", niveau: "" });
  const [data, setData] = useState(null);
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);
  const [analyse, setAnalyse] = useState(false);
  const [toast, setToast] = useState("");

  const charger = useCallback(() => {
    return api.get(`/ia/penurie/${chaineRequete(filtres)}`)
      .then((d) => { setData(d); setErreur(""); })
      .catch((e) => setErreur(messageErreur(e)))
      .finally(() => setChargement(false));
  }, [filtres]);

  useEffect(() => { charger(); }, [charger]);
  // Changer un filtre invalide la dernière interprétation affichée et relance le chargement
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
      const r = await api.post("/ia/penurie/analyser/", { produit: filtres.produit, gouvernorat: filtres.gouvernorat, forcer });
      setResultat(r);
      await charger();
      if (r.ia_disponible && r.nb_analysees) setToast(`${r.nb_analysees} couple(s) produit/région interprété(s).`);
    } catch (e) {
      setErreur(messageErreur(e));
    } finally {
      setAnalyse(false);
    }
  };

  const cellules = data?.cellules || [];
  const gouvernorats = data?.gouvernorats || [];
  const sansGps = gouvernorats.filter((g) => g.latitude === null).length;
  const peutAnalyser = data?.ia?.configuree && data.nb_a_risque > 0;
  const choisir = (g) => changerFiltres({ ...filtres, gouvernorat: filtres.gouvernorat === g ? "" : g });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="flex items-center gap-2 text-2xl font-extrabold text-slate-800"><MapPinned size={26} /> Risque de pénurie régional</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">
          Évaluation par gouvernorat et par produit à partir des demandes en attente, des stocks déclarés, du stock central et des signalements. Gemini interprète et explique ces chiffres ; il n'en invente aucun.
        </p>
      </div>

      <BandeauIA ia={data?.ia} erreur={resultat && !resultat.ia_disponible ? resultat.erreur : null} />
      <MessageErreur texte={erreur} onRetry={actualiser} />

      <Carte>
        <Filtres valeurs={filtres} onChange={changerFiltres} filtres={data?.filtres} />
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="button" onClick={() => lancer(false)} disabled={analyse || chargement || !peutAnalyser} className={classeBouton}
            title={!data?.ia?.configuree ? "Clé Gemini absente" : data?.nb_a_risque === 0 ? "Aucun risque à interpréter" : undefined}>
            {analyse ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />} Interpréter avec l'IA
          </button>
          <button type="button" onClick={() => lancer(true)} disabled={analyse || chargement || !peutAnalyser} className={classeBoutonSecondaire}
            title="Ignore les analyses déjà enregistrées (consomme du quota Gemini)">
            <RefreshCw size={16} /> Relancer sans mémoire
          </button>
        </div>
        {analyse && <p className="mt-3 text-sm text-slate-500" role="status">Interprétation en cours, cela peut prendre quelques secondes…</p>}
      </Carte>

      {resultat?.ia_disponible && (resultat.synthese || resultat.message) && (
        <Carte titre="Synthèse de l'interprétation IA">
          {resultat.message && <p className="text-sm text-slate-500">{resultat.message}</p>}
          {resultat.synthese && <p className="text-sm leading-relaxed text-slate-700">{resultat.synthese}</p>}
          <div className="mt-4"><Liste titre="Recommandations générales" elements={resultat.recommandations_globales} /></div>
        </Carte>
      )}

      {chargement && !data ? <Chargement texte="Évaluation des régions…" /> : (
        <>
          <Carte titre="Carte des gouvernorats" droite={<span className="text-xs text-slate-400">Cliquez sur un point pour filtrer</span>}>
            {gouvernorats.length === 0 ? (
              <EtatVide titre="Aucun gouvernorat à afficher" texte="Aucun commerce n'est rattaché à un gouvernorat." />
            ) : (
              <>
                <div className="overflow-hidden rounded-2xl ring-1 ring-black/5">
                  <CartePenurie gouvernorats={gouvernorats} selection={filtres.gouvernorat} onSelect={choisir} />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  {["FAIBLE", "MOYEN", "ELEVE", "CRITIQUE"].map((n) => <BadgeRisque key={n} niveau={n} />)}
                  {sansGps > 0 && <span>{sansGps} gouvernorat(s) sans position GPS enregistrée : non affiché(s) sur la carte.</span>}
                </div>
              </>
            )}
          </Carte>

          <Carte titre="Couples produit / gouvernorat" droite={<span className="text-xs text-slate-400">{cellules.length} résultat(s) · {data.nb_a_risque} à risque</span>}>
            {cellules.length === 0 ? (
              <EtatVide titre="Aucun résultat" texte="Aucune donnée (demandes en attente ou stocks déclarés) ne correspond à ces filtres." />
            ) : (
              <ul className="space-y-3">{cellules.map((c) => <Cellule key={`${c.gouvernorat}-${c.produit_id}`} cellule={c} />)}</ul>
            )}
          </Carte>

          <Carte titre="Limites de l'évaluation">
            <Liste titre="Ce que les données ne permettent pas" elements={data.limites} />
          </Carte>
        </>
      )}

      <MentionIndicative />
      <Toast message={toast} />
    </div>
  );
}
