import { useEffect, useState } from "react";
import { ArrowDownToLine, RefreshCw, ShieldCheck } from "lucide-react";
import { api } from "../api.js";

function messageErreur(error) {
  return error?.detail || Object.values(error || {}).flat()[0] || "Une erreur est survenue.";
}

export default function AffectationStock() {
  const [apercu, setApercu] = useState(null);
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const [chargement, setChargement] = useState(true);
  const [envoi, setEnvoi] = useState(false);

  async function charger() {
    setChargement(true);
    setErreur("");
    try {
      setApercu(await api.get("/stocks/affectations/apercu/"));
    } catch (error) {
      setErreur(messageErreur(error));
    } finally {
      setChargement(false);
    }
  }

  useEffect(() => {
    let active = true;
    api.get("/stocks/affectations/apercu/")
      .then((data) => {
        if (active) setApercu(data);
      })
      .catch((error) => {
        if (active) setErreur(messageErreur(error));
      })
      .finally(() => {
        if (active) setChargement(false);
      });
    return () => { active = false; };
  }, []);

  async function appliquer() {
    if (!window.confirm("Confirmer cette répartition ? Elle transférera les stocks entre commerces et mettra à jour les demandes.")) return;
    setEnvoi(true);
    setErreur("");
    setSucces("");
    try {
      const resultat = await api.post("/stocks/affectations/appliquer/", {});
      setSucces(`Affectation #${resultat.id} appliquée. Les mouvements et demandes ont été mis à jour.`);
      await charger();
    } catch (error) {
      setErreur(messageErreur(error));
    } finally {
      setEnvoi(false);
    }
  }

  const totalAttribue = (apercu?.produits || []).reduce((total, produit) => total + produit.quantite_attribuee, 0);

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Affectation prioritaire des stocks</h1>
          <p className="mt-1 text-slate-500">Aperçu de la répartition des surplus vers les demandes en attente.</p>
        </div>
        <button type="button" onClick={charger} disabled={chargement} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-60">
          <RefreshCw size={17} /> Actualiser
        </button>
      </div>

      <div className="mt-5 rounded-2xl border border-sky-100 bg-sky-50 p-4 text-sm text-sky-900">
        <strong>Règle appliquée :</strong> les commerces avec le moins de jours de couverture sont servis en premier ; à priorité égale, le stock est partagé équitablement, sans dépasser le besoin ni la capacité. Seul le surplus au-dessus des seuils critiques est transféré.
      </div>

      {erreur && <p role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">{erreur}</p>}
      {succes && <p role="status" className="mt-4 rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800">{succes}</p>}

      {chargement ? (
        <p className="py-12 text-center text-slate-500">Calcul de la répartition…</p>
      ) : !apercu?.produits?.length ? (
        <div className="mt-6 rounded-3xl bg-white p-10 text-center text-slate-500 shadow-lg">
          Aucune demande en attente pouvant être affectée.
        </div>
      ) : (
        <>
          <div className="mt-6 space-y-5">
            {apercu.produits.map((produit) => (
              <article key={produit.produit_id} className="overflow-hidden rounded-3xl bg-white shadow-lg shadow-slate-200/60">
                <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-5">
                  <div>
                    <h2 className="text-xl font-bold text-slate-800">{produit.produit_nom}</h2>
                    <p className="text-sm text-slate-500">
                      Besoin : {produit.besoin_total} · Surplus : {produit.stock_disponible} · Attribué : {produit.quantite_attribuee}
                    </p>
                  </div>
                  {produit.besoin_non_couvert > 0 && (
                    <span className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-700">
                      {produit.besoin_non_couvert} non couvert(s)
                    </span>
                  )}
                </header>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] text-left">
                    <thead>
                      <tr className="border-b border-slate-100 text-xs uppercase text-slate-500">
                        <th className="px-5 py-3">Commerce / région</th>
                        <th className="px-5 py-3">Stock actuel</th>
                        <th className="px-5 py-3">Couverture</th>
                        <th className="px-5 py-3">Besoin</th>
                        <th className="px-5 py-3">Affectation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {produit.commerces.map((commerce) => (
                        <tr key={commerce.commerce_id} className="border-b border-slate-50">
                          <td className="px-5 py-4">
                            <strong className="block text-slate-800">{commerce.commerce_nom}</strong>
                            <span className="text-xs text-slate-500">{commerce.zone}, {commerce.gouvernorat}</span>
                          </td>
                          <td className="px-5 py-4">{commerce.stock_actuel}</td>
                          <td className="px-5 py-4">{commerce.jours_couverture == null ? "Non calculable" : `${commerce.jours_couverture} j`}</td>
                          <td className="px-5 py-4">{commerce.besoin}</td>
                          <td className="px-5 py-4 font-bold text-emerald-700">{commerce.quantite_attribuee}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </article>
            ))}
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-between gap-4 rounded-2xl bg-white p-5 shadow-lg shadow-slate-200/60">
            <p className="text-sm text-slate-600">Total à transférer : <strong>{totalAttribue} unité(s)</strong></p>
            <button type="button" onClick={appliquer} disabled={envoi || totalAttribue === 0} className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white hover:bg-emerald-700 disabled:opacity-60">
              {envoi ? <ArrowDownToLine size={18} className="animate-bounce" /> : <ShieldCheck size={18} />}
              {envoi ? "Application…" : "Confirmer l’affectation"}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
