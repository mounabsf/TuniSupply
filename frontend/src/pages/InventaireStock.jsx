import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ClipboardCheck } from "lucide-react";
import { api } from "../api.js";
import { useAuth } from "../auth/context.js";

const input = "w-full rounded-xl border border-slate-200 bg-white px-3 py-2";

function messageErreur(error) {
  return error?.detail || Object.values(error || {}).flat()[0] || "Une erreur est survenue.";
}

export default function InventaireStock() {
  const { user } = useAuth();
  const [commerces, setCommerces] = useState([]);
  const [commerce, setCommerce] = useState("");
  const [commerceCharge, setCommerceCharge] = useState("");
  const [stocks, setStocks] = useState([]);
  const [quantites, setQuantites] = useState({});
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const [chargement, setChargement] = useState(true);
  const [envoi, setEnvoi] = useState(false);

  useEffect(() => {
    api.get("/commerces/")
      .then((items) => {
        const visibles = user?.role === "COMMERCANT"
          ? items.filter((item) => item.commercant_id === user.id)
          : items;
        setCommerces(visibles);
        if (visibles.length === 1) setCommerce(String(visibles[0].id));
      })
      .catch((error) => setErreur(messageErreur(error)))
      .finally(() => setChargement(false));
  }, [user]);

  useEffect(() => {
    if (!commerce) {
      return;
    }
    let active = true;
    api.get(`/stocks/?commerce=${encodeURIComponent(commerce)}`)
      .then((items) => {
        if (!active) return;
        setStocks(items);
        setQuantites(Object.fromEntries(items.map((stock) => [stock.produit, String(stock.quantite)])));
        setCommerceCharge(commerce);
        setErreur("");
      })
      .catch((error) => {
        if (active) {
          setStocks([]);
          setErreur(messageErreur(error));
          setCommerceCharge(commerce);
        }
      })
      .finally(() => {
        if (active) setChargement(false);
      });
    return () => { active = false; };
  }, [commerce]);

  async function enregistrer(event) {
    event.preventDefault();
    setErreur("");
    setSucces("");
    setEnvoi(true);
    try {
      const inventaire = await api.post("/stocks/inventaires/", {
        commerce: Number(commerce),
        lignes: stocks.map((stock) => ({
          produit: stock.produit,
          quantite_comptee: Number(quantites[stock.produit]),
        })),
      });
      setSucces(`Inventaire du ${inventaire.date_inventaire} enregistré. Les écarts ont été ajoutés à l’historique.`);
    } catch (error) {
      setErreur(messageErreur(error));
    } finally {
      setEnvoi(false);
    }
  }

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Inventaire physique</h1>
          <p className="mt-1 text-slate-500">Saisissez le comptage quotidien ; les écarts seront journalisés.</p>
        </div>
        <Link to="/stocks" className="rounded-xl border border-slate-200 px-4 py-2 font-semibold text-slate-600 hover:bg-white">
          Retour aux stocks
        </Link>
      </div>

      <form onSubmit={enregistrer} className="mt-6 rounded-3xl bg-white p-6 shadow-lg shadow-slate-200/60">
        <label className="block max-w-lg text-sm font-semibold text-slate-700">
          Commerce
          <select required value={commerce} onChange={(event) => setCommerce(event.target.value)} className={`${input} mt-2`}>
            <option value="">Choisir un commerce</option>
            {commerces.map((item) => (
              <option key={item.id} value={item.id}>{item.nom_boutique} — {item.gouvernorat}</option>
            ))}
          </select>
        </label>

        {erreur && <p role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
        {succes && <p role="status" className="mt-4 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{succes}</p>}
        {chargement || (commerce && commerceCharge !== commerce) ? (
          <p className="py-8 text-center text-slate-500">Chargement…</p>
        ) : !commerce ? (
          <p className="py-8 text-center text-slate-500">Sélectionnez un commerce pour commencer.</p>
        ) : stocks.length === 0 ? (
          <p className="py-8 text-center text-slate-500">Aucun produit actif à inventorier dans ce commerce.</p>
        ) : (
          <>
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[560px] text-left">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase text-slate-500">
                    <th className="px-3 py-3">Produit</th>
                    <th className="px-3 py-3">Stock théorique</th>
                    <th className="px-3 py-3">Quantité comptée</th>
                  </tr>
                </thead>
                <tbody>
                  {stocks.map((stock) => (
                    <tr key={stock.id} className="border-b border-slate-100">
                      <td className="px-3 py-3 font-semibold">{stock.produit_nom}</td>
                      <td className="px-3 py-3">{stock.quantite}</td>
                      <td className="px-3 py-3">
                        <input
                          aria-label={`Quantité comptée pour ${stock.produit_nom}`}
                          required
                          min="0"
                          step="1"
                          type="number"
                          value={quantites[stock.produit] ?? ""}
                          onChange={(event) => setQuantites((current) => ({
                            ...current,
                            [stock.produit]: event.target.value,
                          }))}
                          className={`${input} max-w-40`}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <button disabled={envoi} className="mt-5 inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">
              <ClipboardCheck size={18} />
              {envoi ? "Enregistrement…" : "Valider l’inventaire du jour"}
            </button>
          </>
        )}
      </form>
    </section>
  );
}
