import { useEffect, useState } from "react";
import { CheckCircle2, PackageCheck, TriangleAlert } from "lucide-react";
import { api } from "../api.js";

export default function AffectationStock() {
  const [resultat, setResultat] = useState(null);
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(true);

  const charger = () => {
    setChargement(true);
    setErreur("");
    api.get("/affectation-stocks/")
      .then(setResultat)
      .catch((error) => setErreur(error.detail || "Impossible de calculer les affectations."))
      .finally(() => setChargement(false));
  };

  useEffect(charger, []);

  async function appliquer() {
    if (!window.confirm("Appliquer ces affectations aux demandes en attente ?")) return;
    setErreur("");
    setChargement(true);
    try {
      setResultat(await api.post("/affectation-stocks/", {}));
    } catch (error) {
      setErreur(error.detail || "Impossible d'appliquer les affectations.");
    } finally {
      setChargement(false);
    }
  }

  const affectations = resultat?.affectations || [];

  return (
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Affectation des stocks</h1>
          <p className="mt-1 text-slate-500">Priorisation des besoins et rationnement équitable.</p>
        </div>
        {resultat && (
          <button type="button" onClick={appliquer}
            disabled={chargement || resultat.appliquee}
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-50">
            <CheckCircle2 size={18} />
            {resultat.appliquee ? "Affectations appliquées" : "Appliquer les affectations"}
          </button>
        )}
      </div>

      {erreur && <p role="alert" className="mt-6 rounded-2xl bg-rose-50 p-4 text-sm text-rose-700">{erreur}</p>}

      {chargement ? (
        <p className="mt-8 rounded-3xl bg-white p-10 text-center text-slate-400 shadow">Calcul en cours…</p>
      ) : (
        <>
          {resultat?.regles && (
            <div className="mt-6 grid gap-3 md:grid-cols-2">
              <div className="rounded-2xl bg-white p-4 shadow">
                <p className="text-xs font-bold uppercase text-slate-400">Règle de priorité</p>
                <p className="mt-1 text-sm font-semibold text-slate-700">{resultat.regles.priorite}</p>
              </div>
              <div className="rounded-2xl bg-white p-4 shadow">
                <p className="text-xs font-bold uppercase text-slate-400">Rationnement</p>
                <p className="mt-1 text-sm font-semibold text-slate-700">{resultat.regles.rationnement}</p>
              </div>
            </div>
          )}

          {affectations.length === 0 ? (
            <p className="mt-6 rounded-3xl bg-white p-10 text-center text-slate-400 shadow">
              Aucune demande en attente à affecter.
            </p>
          ) : (
            <div className="mt-6 grid gap-5 md:grid-cols-2">
              {affectations.map((affectation) => (
                <article key={affectation.demande_id} className="rounded-3xl bg-white p-6 shadow-lg shadow-slate-200/60">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold uppercase text-slate-400">Demande #{affectation.demande_id}</p>
                      <h2 className="mt-1 text-lg font-bold text-slate-800">{affectation.commerce}</h2>
                      <p className="text-sm text-slate-400">{affectation.zone}</p>
                    </div>
                    <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-700">
                      Score {Number(affectation.score_legitime)}%
                    </span>
                  </div>
                  <div className="mt-5 space-y-3">
                    {affectation.lignes.map((ligne) => {
                      const manque = Number(ligne.manque) > 0;
                      return (
                        <div key={ligne.ligne_id} className="rounded-2xl bg-slate-50 p-4">
                          <div className="flex items-center gap-2 font-semibold text-slate-700">
                            {manque
                              ? <TriangleAlert size={17} className="text-amber-500" />
                              : <PackageCheck size={17} className="text-emerald-600" />}
                            {ligne.produit}
                          </div>
                          <div className="mt-3 grid grid-cols-3 gap-2 text-center text-xs">
                            <div className="rounded-xl bg-white p-2">
                              <p className="text-slate-400">Demandé</p>
                              <p className="mt-1 font-bold text-slate-700">{ligne.quantite_demandee}</p>
                            </div>
                            <div className="rounded-xl bg-emerald-50 p-2">
                              <p className="text-emerald-600">Accordé</p>
                              <p className="mt-1 font-bold text-emerald-800">{ligne.quantite_accordee}</p>
                            </div>
                            <div className="rounded-xl bg-amber-50 p-2">
                              <p className="text-amber-600">Manque</p>
                              <p className="mt-1 font-bold text-amber-800">{ligne.manque}</p>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </article>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
