import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowLeftRight,
  ClipboardCheck,
  Pencil,
  Plus,
  Settings2,
  Trash2,
} from "lucide-react";
import { api } from "../api.js";
import { useAuth } from "../auth/context.js";

const input = "mt-1 w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5";

function messageErreur(error, fallback) {
  return error?.detail || Object.values(error || {}).flat()[0] || fallback;
}

export default function Stocks() {
  const { user } = useAuth();
  const [commerces, setCommerces] = useState([]);
  const [produitsCatalogue, setProduitsCatalogue] = useState([]);
  const [commerce, setCommerce] = useState("");
  const [gouvernorat, setGouvernorat] = useState("");
  const [stocks, setStocks] = useState([]);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);
  const [requeteChargee, setRequeteChargee] = useState(null);
  const [actualisation, setActualisation] = useState(0);
  const [mouvement, setMouvement] = useState(null);
  const [parametres, setParametres] = useState(null);
  const [typeMouvement, setTypeMouvement] = useState("VENTE");
  const [quantiteMouvement, setQuantiteMouvement] = useState("1");
  const [motifMouvement, setMotifMouvement] = useState("");
  const [envoi, setEnvoi] = useState(false);
  const peutModifier = ["ADMIN", "COMMERCANT"].includes(user?.role);
  const peutAffecter = ["ADMIN", "GROSSISTE"].includes(user?.role);
  const estAdmin = user?.role === "ADMIN";
  const queryKey = new URLSearchParams([
    ...(commerce ? [["commerce", commerce]] : []),
    ...(gouvernorat ? [["gouvernorat", gouvernorat]] : []),
  ]).toString();

  useEffect(() => {
    Promise.all([api.get("/commerces/"), api.get("/produits/")])
      .then(([items, produits]) => {
        const visibles = user?.role === "COMMERCANT"
          ? items.filter((item) => item.commercant_id === user.id)
          : items;
        setCommerces(visibles);
        setProduitsCatalogue(produits);
      })
      .catch((error) => setErreur(messageErreur(error, "Impossible de charger les commerces.")));
  }, [user]);

  useEffect(() => {
    let active = true;
    api.get(`/stocks/${queryKey ? `?${queryKey}` : ""}`)
      .then((data) => {
        if (active) {
          setStocks(data);
          setRequeteChargee(queryKey);
          setErreur("");
        }
      })
      .catch((error) => {
        if (active) {
          setErreur(messageErreur(error, "Impossible de charger les stocks."));
          setRequeteChargee(queryKey);
        }
      })
      .finally(() => {
        if (active) setChargement(false);
      });
    return () => { active = false; };
  }, [queryKey, actualisation]);

  async function supprimer(stock) {
    if (!window.confirm(`Retirer ${stock.produit_nom} de la liste active de ${stock.commerce_nom} ?`)) return;
    setErreur("");
    try {
      await api.delete(`/stocks/${stock.id}/`);
      setActualisation((value) => value + 1);
    } catch (error) {
      setErreur(messageErreur(error, "Impossible de retirer ce stock."));
    }
  }

  function ouvrirMouvement(stock) {
    setMouvement(stock);
    setTypeMouvement("VENTE");
    setQuantiteMouvement("1");
    setMotifMouvement("");
  }

  async function enregistrerMouvement(event) {
    event.preventDefault();
    setEnvoi(true);
    setErreur("");
    try {
      await api.post("/stocks/mouvements/", {
        commerce: mouvement.commerce,
        produit: mouvement.produit,
        type_mouvement: typeMouvement,
        quantite: Number(quantiteMouvement),
        motif: motifMouvement,
      });
      setMouvement(null);
      setActualisation((value) => value + 1);
    } catch (error) {
      setErreur(messageErreur(error, "Impossible d’enregistrer le mouvement."));
    } finally {
      setEnvoi(false);
    }
  }

  function ouvrirParametres(stock) {
    const produitId = stock.produit ?? stock.id;
    setParametres({
      produit: produitId,
      nom: stock.produit_nom ?? stock.nom,
      seuil_alerte: String(stock.seuil_alerte_produit ?? stock.seuil_alerte ?? 0),
      indisponible_national: stock.produit_indisponible_national ?? stock.indisponible_national,
      motif_rupture: stock.produit_motif_rupture ?? stock.motif_rupture ?? "",
    });
  }

  async function enregistrerParametres(event) {
    event.preventDefault();
    setEnvoi(true);
    setErreur("");
    try {
      await api.patch(`/stocks/produits/${parametres.produit}/`, {
        seuil_alerte: Number(parametres.seuil_alerte),
        indisponible_national: parametres.indisponible_national,
        motif_rupture: parametres.indisponible_national ? parametres.motif_rupture : "",
      });
      setParametres(null);
      setActualisation((value) => value + 1);
    } catch (error) {
      setErreur(messageErreur(error, "Impossible de modifier les paramètres du produit."));
    } finally {
      setEnvoi(false);
    }
  }

  const regions = [...new Set(commerces.map((item) => item.gouvernorat).filter(Boolean))].sort();

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">
            {user?.role === "INSPECTEUR" ? "Grille de contrôle des stocks" : "Stocks des commerces"}
          </h1>
          <p className="mt-1 text-slate-500">
            Quantités, seuils, rythme moyen des sorties et couverture prévisionnelle.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/stock" className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 font-semibold text-slate-700 hover:bg-slate-50">
            Inventaire central
          </Link>
          <Link to="/stock/historique" className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 font-semibold text-slate-700 hover:bg-slate-50">
            Historique central
          </Link>
          {peutModifier && (
            <Link to="/stocks/inventaire" className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 font-semibold text-slate-700 hover:bg-slate-50">
              <ClipboardCheck size={18} /> Inventaire du jour
            </Link>
          )}
          {peutAffecter && (
            <Link to="/stocks/affectations" className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 font-semibold text-slate-700 hover:bg-slate-50">
              <ArrowLeftRight size={18} /> Affectations prioritaires
            </Link>
          )}
          {peutModifier && (
            <Link to={`/stocks/nouveau${commerce ? `?commerce=${encodeURIComponent(commerce)}` : ""}`}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white hover:bg-emerald-700">
              <Plus size={18} /> Ajouter au stock
            </Link>
          )}
        </div>
      </div>

      <div className="mt-6 rounded-3xl bg-white p-5 shadow-lg shadow-slate-200/60">
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block text-sm font-semibold text-slate-700">
            Filtrer par gouvernorat
            <select value={gouvernorat} onChange={(event) => { setGouvernorat(event.target.value); setCommerce(""); }}
              className={`${input} mt-2`}>
              <option value="">Tous les gouvernorats</option>
              {regions.map((region) => <option key={region} value={region}>{region}</option>)}
            </select>
          </label>
          <label className="block text-sm font-semibold text-slate-700">
            Filtrer par commerce
            <select value={commerce} onChange={(event) => setCommerce(event.target.value)}
              className={`${input} mt-2`}>
              {user?.role !== "COMMERCANT" && <option value="">Tous les commerces</option>}
              {commerces.filter((item) => !gouvernorat || item.gouvernorat === gouvernorat).map((item) => (
                <option key={item.id} value={item.id}>{item.nom_boutique} — {item.gouvernorat}</option>
              ))}
            </select>
          </label>
        </div>

        {erreur && <p role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
        {chargement || requeteChargee !== queryKey ? (
          <p className="py-10 text-center text-slate-500">Chargement des stocks…</p>
        ) : stocks.length === 0 ? (
          <p className="py-10 text-center text-slate-500">Aucun produit en stock pour ces filtres.</p>
        ) : (
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[1100px] border-collapse text-left">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="px-3 py-3">Produit</th>
                  <th className="px-3 py-3">Commerce / région</th>
                  <th className="px-3 py-3">Quantité</th>
                  <th className="px-3 py-3">Seuil</th>
                  <th className="px-3 py-3">Ventes moy. / jour</th>
                  <th className="px-3 py-3">Couverture</th>
                  <th className="px-3 py-3">Rotation / capacité</th>
                  <th className="px-3 py-3">État</th>
                  {peutModifier && <th className="px-3 py-3">Actions</th>}
                </tr>
              </thead>
              <tbody>
                {stocks.map((stock) => (
                  <tr key={stock.id} className={`border-b border-slate-100 ${stock.est_critique ? "bg-rose-50 text-rose-900" : ""}`}>
                    <td className="px-3 py-4 font-semibold">
                      {stock.produit_nom}
                      {stock.produit_indisponible_national && (
                        <span className="mt-1 block text-xs font-bold text-rose-700">Rupture nationale</span>
                      )}
                    </td>
                    <td className="px-3 py-4">
                      <span className="block">{stock.commerce_nom}</span>
                      <span className="text-xs text-slate-500">{stock.zone_nom}, {stock.gouvernorat}</span>
                    </td>
                    <td className="px-3 py-4">{stock.quantite}</td>
                    <td className="px-3 py-4">{stock.seuil_critique_effectif}</td>
                    <td className="px-3 py-4">{stock.rythme_vente_moyen ?? "Pas d’historique"}</td>
                    <td className="px-3 py-4">
                      {stock.jours_avant_epuisement == null ? "Pas d’historique" : `${stock.jours_avant_epuisement} j`}
                    </td>
                    <td className="px-3 py-4 text-sm">
                      <span className="block">Cible : {stock.duree_rotation_cible_jours} j</span>
                      <span className={stock.capacite_depassee ? "font-bold text-rose-700" : "text-slate-500"}>
                        Capacité : {stock.capacite_max ?? "—"} · conseillée : {stock.capacite_recommandee ?? "—"}
                      </span>
                    </td>
                    <td className="px-3 py-4">
                      <span className={`rounded-full px-3 py-1 text-xs font-bold ${stock.est_critique ? "bg-rose-100 text-rose-800" : "bg-emerald-100 text-emerald-800"}`}>
                        {stock.est_critique ? "Seuil critique" : "Disponible"}
                      </span>
                    </td>
                    {peutModifier && (
                      <td className="px-3 py-4">
                        <div className="flex gap-1">
                          <button type="button" onClick={() => ouvrirMouvement(stock)} title="Enregistrer une vente ou sortie"
                            className="rounded-lg p-2 text-emerald-700 hover:bg-emerald-50"><ArrowLeftRight size={17} /></button>
                          <Link to={`/stocks/${stock.id}/modifier`} aria-label={`Modifier ${stock.produit_nom}`}
                            className="rounded-lg p-2 text-sky-700 hover:bg-sky-50"><Pencil size={17} /></Link>
                          <button type="button" onClick={() => supprimer(stock)} aria-label={`Retirer ${stock.produit_nom}`}
                            className="rounded-lg p-2 text-rose-700 hover:bg-rose-50"><Trash2 size={17} /></button>
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {estAdmin && (
        <div className="mt-6 rounded-3xl bg-white p-5 shadow-lg shadow-slate-200/60">
          <div className="mb-4">
            <h2 className="text-xl font-bold text-slate-800">Seuils et disponibilité nationale</h2>
            <p className="text-sm text-slate-500">Paramètres globaux de chaque produit, y compris ceux sans stock actif.</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left">
              <thead>
                <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <th className="px-3 py-3">Produit</th>
                  <th className="px-3 py-3">Seuil d’alerte global</th>
                  <th className="px-3 py-3">Disponibilité</th>
                  <th className="px-3 py-3">Action</th>
                </tr>
              </thead>
              <tbody>
                {produitsCatalogue.map((produit) => (
                  <tr key={produit.id} className="border-b border-slate-100">
                    <td className="px-3 py-3 font-semibold">{produit.nom}</td>
                    <td className="px-3 py-3">{produit.seuil_alerte}</td>
                    <td className="px-3 py-3">
                      {produit.indisponible_national ? (
                        <span className="text-sm font-bold text-rose-700">Rupture nationale</span>
                      ) : (
                        <span className="text-sm font-semibold text-emerald-700">Disponible</span>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <button type="button" onClick={() => ouvrirParametres(produit)}
                        className="inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-amber-700 hover:bg-amber-50">
                        <Settings2 size={16} /> Modifier
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {mouvement && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-4">
          <form onSubmit={enregistrerMouvement} className="w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl">
            <h2 className="text-xl font-bold text-slate-800">Mouvement — {mouvement.produit_nom}</h2>
            <p className="mt-1 text-sm text-slate-500">{mouvement.commerce_nom} · Stock actuel : {mouvement.quantite}</p>
            <label className="mt-5 block text-sm font-semibold text-slate-700">
              Type
              <select value={typeMouvement} onChange={(event) => setTypeMouvement(event.target.value)} className={input}>
                <option value="VENTE">Vente (consommation)</option>
                <option value="SORTIE">Autre sortie</option>
                <option value="ENTREE">Entrée</option>
                <option value="AJUSTEMENT">Ajustement signé</option>
              </select>
            </label>
            <label className="mt-4 block text-sm font-semibold text-slate-700">
              {typeMouvement === "AJUSTEMENT" ? "Variation (+ / −)" : "Quantité"}
              <input required type="number" step="1" min={typeMouvement === "AJUSTEMENT" ? undefined : "1"}
                value={quantiteMouvement} onChange={(event) => setQuantiteMouvement(event.target.value)} className={input} />
            </label>
            <label className="mt-4 block text-sm font-semibold text-slate-700">
              Motif (facultatif)
              <input maxLength="240" value={motifMouvement} onChange={(event) => setMotifMouvement(event.target.value)} className={input} />
            </label>
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" onClick={() => setMouvement(null)} className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-600">Annuler</button>
              <button disabled={envoi} className="rounded-xl bg-emerald-600 px-5 py-2 font-semibold text-white disabled:opacity-60">
                {envoi ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
          </form>
        </div>
      )}

      {parametres && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-slate-950/40 p-4">
          <form onSubmit={enregistrerParametres} className="w-full max-w-lg rounded-3xl bg-white p-6 shadow-2xl">
            <h2 className="text-xl font-bold text-slate-800">Paramètres — {parametres.nom}</h2>
            <label className="mt-5 block text-sm font-semibold text-slate-700">
              Seuil d’alerte global du produit
              <input required min="0" step="1" type="number" value={parametres.seuil_alerte}
                onChange={(event) => setParametres((value) => ({ ...value, seuil_alerte: event.target.value }))} className={input} />
            </label>
            <label className="mt-5 flex items-center gap-3 text-sm font-semibold text-slate-700">
              <input type="checkbox" checked={parametres.indisponible_national}
                onChange={(event) => setParametres((value) => ({ ...value, indisponible_national: event.target.checked }))} />
              Désactiver temporairement en cas de rupture nationale
            </label>
            {parametres.indisponible_national && (
              <label className="mt-4 block text-sm font-semibold text-slate-700">
                Motif obligatoire
                <input required maxLength="240" value={parametres.motif_rupture}
                  onChange={(event) => setParametres((value) => ({ ...value, motif_rupture: event.target.value }))} className={input} />
              </label>
            )}
            <div className="mt-6 flex justify-end gap-3">
              <button type="button" onClick={() => setParametres(null)} className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-600">Annuler</button>
              <button disabled={envoi} className="rounded-xl bg-emerald-600 px-5 py-2 font-semibold text-white disabled:opacity-60">
                {envoi ? "Enregistrement…" : "Enregistrer"}
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
