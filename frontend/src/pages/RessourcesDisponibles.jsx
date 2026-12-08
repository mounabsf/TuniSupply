import { useEffect, useState } from "react";
import { api } from "../api.js";

const formaterQuantite = (quantite) =>
  Number(quantite).toLocaleString("fr-FR", { maximumFractionDigits: 2 });

export default function RessourcesDisponibles() {
  const [disponibilites, setDisponibilites] = useState([]);
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    let active = true;
    const charger = () => {
      api.get("/ressources/lots/disponibilite/")
        .then((resultat) => {
          if (!active) return;
          setDisponibilites(resultat);
          setErreur("");
        })
        .catch((e) => {
          if (!active) return;
          setErreur(e.detail || "Impossible de charger les disponibilités.");
        })
        .finally(() => {
          if (active) setChargement(false);
        });
    };

    charger();
    const minuteur = setInterval(charger, 10000);
    return () => {
      active = false;
      clearInterval(minuteur);
    };
  }, []);

  const centres = Object.values(disponibilites.reduce((groupes, ligne) => {
    groupes[ligne.centre_id] ??= { id: ligne.centre_id, nom: ligne.centre_nom, produits: [] };
    groupes[ligne.centre_id].produits.push(ligne);
    return groupes;
  }, {}));

  return (
    <div>
      <div>
        <h1 className="text-3xl font-extrabold text-slate-800">Disponibilités des centres</h1>
        <p className="mt-2 text-slate-500">
          Consultez les quantités disponibles par produit et par centre avant de créer une demande.
        </p>
      </div>

      <p className="mt-5 rounded-2xl bg-sky-50 p-4 text-sm text-sky-800">
        Ces quantités sont indicatives et ne limitent pas les quantités que vous pouvez demander.
      </p>

      {erreur && <p role="alert" className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {chargement && <p className="mt-6 text-slate-500">Chargement des disponibilités…</p>}
      {!chargement && !erreur && centres.length === 0 && (
        <p className="mt-6 rounded-2xl bg-white p-6 text-slate-500 shadow">
          Aucune ressource disponible pour le moment.
        </p>
      )}

      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        {centres.map((centre) => (
          <section key={centre.id} className="rounded-3xl bg-white p-6 shadow-lg shadow-slate-200/60">
            <h2 className="text-xl font-bold text-slate-800">{centre.nom}</h2>
            <div className="mt-4 divide-y divide-slate-100">
              {centre.produits.map((produit) => (
                <div key={produit.type_ressource} className="flex items-center justify-between gap-4 py-3">
                  <span className="font-medium text-slate-700">{produit.type_ressource}</span>
                  <span className="shrink-0 font-bold text-emerald-700">
                    {formaterQuantite(produit.quantite_disponible)}
                  </span>
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
