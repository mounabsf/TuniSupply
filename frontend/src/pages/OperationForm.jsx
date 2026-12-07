import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import { messagesErreur } from "../roles.js";

const input = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";

export default function OperationForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [datePrevue, setDatePrevue] = useState("");
  const [itineraire, setItineraire] = useState("");
  const [logisticiens, setLogisticiens] = useState([]);
  const [centres, setCentres] = useState([]);
  const [zones, setZones] = useState([]);
  const [lots, setLots] = useState([]);
  const [demandesDisponibles, setDemandesDisponibles] = useState([]);
  const [logisticien, setLogisticien] = useState("");
  const [centreDepart, setCentreDepart] = useState("");
  const [ressources, setRessources] = useState([]);
  const [quantitesRessources, setQuantitesRessources] = useState({});
  const [quantitesInitiales, setQuantitesInitiales] = useState({});
  const [zonesDesservies, setZonesDesservies] = useState([]);
  const [demandesSelectionnees, setDemandesSelectionnees] = useState([]);
  const [erreurs, setErreurs] = useState([]);
  const [erreurChargement, setErreurChargement] = useState("");
  const [editable, setEditable] = useState(true);
  const [chargement, setChargement] = useState(true);

  useEffect(() => {
    let active = true;

    Promise.all([
      api.get("/logisticiens/"),
      api.get("/ressources/centres/"),
      api.get("/ressources/lots/"),
      api.get("/zones-desservies/"),
      api.get(`/operations/demandes-disponibles/${id ? `?operation=${encodeURIComponent(id)}` : ""}`),
      id ? api.get(`/operations/${id}/`) : Promise.resolve(null),
    ])
      .then(([listeLogisticiens, listeCentres, listeLots, listeZones, demandes, operation]) => {
        if (!active) return;
        setLogisticiens(listeLogisticiens);
        setCentres(listeCentres);
        setLots(listeLots);
        setZones(listeZones);
        setDemandesDisponibles(demandes);
        if (operation) {
          setDatePrevue(operation.date_prevue);
          setItineraire(operation.itineraire_optimise);
          setLogisticien(operation.logisticien ? String(operation.logisticien) : "");
          setCentreDepart(operation.centre_depart ? String(operation.centre_depart) : "");
          setRessources((operation.ressources || []).map(String));
          const allocations = Object.fromEntries(
            (operation.ressources_detail || [])
              .filter((resource) => resource.quantite_reservee !== null)
              .map((resource) => [String(resource.id), resource.quantite_reservee]),
          );
          setQuantitesRessources(allocations);
          setQuantitesInitiales(allocations);
          setZonesDesservies((operation.zones_desservies || []).map(String));
          setDemandesSelectionnees(
            (operation.demandes_detail || [])
              .filter((demande) => demande.statut === "ACCEPTEE")
              .map((demande) => String(demande.id)),
          );
          setEditable(operation.peut_modifier);
          if (!operation.peut_modifier) {
            setErreurs(["Seule une opération planifiée peut être modifiée."]);
          }
        }
      })
      .catch((err) => {
        if (active) setErreurChargement(messagesErreur(err).join(" "));
      })
      .finally(() => {
        if (active) setChargement(false);
      });

    return () => { active = false; };
  }, [id]);

  const changerCentre = (value) => {
    setCentreDepart(value);
    const conserves = ressources.filter((resourceId) =>
      lots.some((lot) => String(lot.id) === resourceId && String(lot.centre) === value),
    );
    setRessources(conserves);
    setQuantitesRessources((quantites) => Object.fromEntries(
      Object.entries(quantites).filter(([resourceId]) => conserves.includes(resourceId)),
    ));
  };

  const changerRessource = (event) => {
    const { checked, value } = event.target;
    setErreurs([]);
    setRessources((selection) =>
      checked
        ? [...new Set([...selection, value])]
        : selection.filter((resourceId) => resourceId !== value),
    );
    setQuantitesRessources((quantites) => {
      if (checked) return { ...quantites, [value]: quantites[value] || "" };
      return Object.fromEntries(
        Object.entries(quantites).filter(([resourceId]) => resourceId !== value),
      );
    });
  };

  const changerQuantiteRessource = (resourceId, value) => {
    setErreurs([]);
    setQuantitesRessources((quantites) => ({ ...quantites, [resourceId]: value }));
  };

  const changerZone = (event) => {
    const { checked, value } = event.target;
    if (
      !checked
      && demandesDisponibles.some((demande) =>
        demandesSelectionnees.includes(String(demande.id)) && String(demande.zone_id) === value)
    ) {
      setErreurs(["Retirez d’abord les demandes de cette zone avant de la retirer de l’itinéraire."]);
      return;
    }
    setZonesDesservies((selection) =>
      checked
        ? [...new Set([...selection, value])]
        : selection.filter((zoneId) => zoneId !== value),
    );
  };

  const changerDemande = (event) => {
    const { checked, value } = event.target;
    const demande = demandesDisponibles.find((item) => String(item.id) === value);
    if (!demande) return;
    setErreurs([]);
    setDemandesSelectionnees((selection) =>
      checked
        ? [...new Set([...selection, value])]
        : selection.filter((demandeId) => demandeId !== value),
    );
    if (checked) {
      setZonesDesservies((selection) =>
        [...new Set([...selection, String(demande.zone_id)])],
      );
    }
  };

  const envoyer = async (event) => {
    event.preventDefault();
    setErreurs([]);
    const data = {
      date_prevue: datePrevue,
      itineraire_optimise: itineraire,
      logisticien: Number(logisticien),
      centre_depart: Number(centreDepart),
      ressources: ressources.map(Number),
      quantites_ressources: Object.fromEntries(
        ressources.map((resourceId) => [resourceId, quantitesRessources[resourceId]]),
      ),
      zones_desservies: zonesDesservies.map(Number),
      demandes: demandesSelectionnees.map(Number),
    };
    try {
      if (id) await api.put(`/operations/${id}/`, data);
      else await api.post("/operations/", data);
      navigate("/logistique");
    } catch (err) {
      setErreurs(messagesErreur(err));
    }
  };

  if (chargement) {
    return <p className="rounded-3xl bg-white p-8 text-center text-slate-500">Chargement de l’opération…</p>;
  }

  if (erreurChargement || !editable) {
    return (
      <div className="rounded-3xl bg-white p-8 shadow-lg">
        <p role="alert" className="text-sm text-rose-600">
          {erreurChargement || erreurs[0]}
        </p>
        <Link to="/logistique" className="mt-5 inline-flex rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">
          Retour aux opérations
        </Link>
      </div>
    );
  }

  const lotsDuCentre = lots.filter((lot) => String(lot.centre) === centreDepart);

  return (
    <form onSubmit={envoyer} className="mx-auto max-w-2xl rounded-3xl bg-white p-8 shadow-xl shadow-slate-200/60">
      <h1 className="text-2xl font-extrabold text-slate-800">
        {id ? "Modifier l’opération logistique" : "Planifier une opération logistique"}
      </h1>
      <p className="mt-2 text-sm text-slate-500">
        Une opération peut être modifiée uniquement tant qu’elle est planifiée.
      </p>

      <label htmlFor="date-prevue" className="mt-6 block text-sm font-semibold">Date prévue</label>
      <input
        id="date-prevue"
        type="date"
        required
        className={`${input} mt-1`}
        value={datePrevue}
        onChange={(event) => setDatePrevue(event.target.value)}
      />

      <label htmlFor="logisticien" className="mt-5 block text-sm font-semibold">Logisticien responsable</label>
      <select
        id="logisticien"
        required
        className={`${input} mt-1`}
        value={logisticien}
        onChange={(event) => setLogisticien(event.target.value)}
      >
        <option value="">-- Choisir un logisticien --</option>
        {logisticiens.map((personne) => (
          <option key={personne.id} value={personne.id}>
            {personne.nom}{personne.depot_rattachement ? ` — ${personne.depot_rattachement}` : ""}
          </option>
        ))}
      </select>

      <label htmlFor="centre-depart" className="mt-5 block text-sm font-semibold">Centre de départ</label>
      <select
        id="centre-depart"
        required
        className={`${input} mt-1`}
        value={centreDepart}
        onChange={(event) => changerCentre(event.target.value)}
      >
        <option value="">-- Choisir un centre --</option>
        {centres.map((centre) => (
          <option key={centre.id} value={centre.id}>{centre.nom}</option>
        ))}
      </select>

      <fieldset className="mt-5">
        <legend className="text-sm font-semibold">Zones desservies</legend>
        <p className="mt-1 text-xs text-slate-500">
          Les quantités affectées sont réservées. Elles sont déduites du stock du centre quand tous les commerces confirment la réception.
        </p>
        {zones.length === 0 ? (
          <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Aucune zone géographique n’est enregistrée.
          </p>
        ) : (
          <div className="mt-2 max-h-56 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-3">
            {zones.map((zone) => (
              <label key={zone.id} className="flex cursor-pointer items-start gap-3 rounded-lg p-2 hover:bg-slate-50">
                <input
                  type="checkbox"
                  value={zone.id}
                  checked={zonesDesservies.includes(String(zone.id))}
                  onChange={changerZone}
                  className="mt-1 h-4 w-4 rounded accent-emerald-600"
                />
                <span className="text-sm text-slate-700">{zone.nom} — {zone.gouvernorat}</span>
              </label>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-sm font-semibold">Commerces et demandes à livrer</legend>
        <p className="mt-1 text-xs text-slate-500">
          Sélectionnez les demandes acceptées qui seront transportées par cette opération.
          Les demandes déjà affectées à une autre opération ne sont pas proposées.
        </p>
        {demandesDisponibles.length === 0 ? (
          <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Aucune demande acceptée disponible pour cette opération.
          </p>
        ) : (
          <div className="mt-2 max-h-64 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-3">
            {demandesDisponibles.map((demande) => (
              <label key={demande.id} className="flex cursor-pointer items-start gap-3 rounded-lg p-2 hover:bg-slate-50">
                <input
                  type="checkbox"
                  value={demande.id}
                  checked={demandesSelectionnees.includes(String(demande.id))}
                  onChange={changerDemande}
                  className="mt-1 h-4 w-4 rounded accent-emerald-600"
                />
                <span className="text-sm text-slate-700">
                  <span className="font-semibold">{demande.commerce_nom}</span>
                  <span className="ml-2 text-slate-500">
                    {demande.zone_nom} — {demande.gouvernorat}
                  </span>
                  <span className="mt-1 block text-xs text-slate-500">
                    {demande.lignes.map((ligne) => `${ligne.produit_nom} × ${ligne.quantite}`).join(" · ")}
                  </span>
                </span>
              </label>
            ))}
          </div>
        )}
      </fieldset>

      <fieldset className="mt-5">
        <legend className="text-sm font-semibold">Ressources transportées</legend>
        {!centreDepart ? (
          <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Choisissez un centre de départ pour afficher ses lots.
          </p>
        ) : lotsDuCentre.length === 0 ? (
          <p className="mt-2 rounded-xl bg-slate-50 p-4 text-sm text-slate-500">
            Aucun lot n’est disponible dans ce centre.
          </p>
        ) : (
          <div className="mt-2 max-h-72 space-y-2 overflow-y-auto rounded-xl border border-slate-200 p-3">
            {lotsDuCentre.map((lot) => {
              const resourceId = String(lot.id);
              const selectionne = ressources.includes(resourceId);
              const disponible = Number(lot.quantite_disponible || 0)
                + Number(quantitesInitiales[resourceId] || 0);
              const utilisable = lot.etat === "CONFORME" && disponible > 0;
              return (
                <div key={lot.id} className="rounded-lg p-2 hover:bg-slate-50">
                  <div className="flex items-start gap-3">
                    <input
                      id={`lot-${lot.id}`}
                      type="checkbox"
                      value={lot.id}
                      checked={selectionne}
                      disabled={!selectionne && !utilisable}
                      onChange={changerRessource}
                      className="mt-1 h-4 w-4 rounded accent-emerald-600"
                    />
                    <div className="min-w-0 flex-1">
                      <label htmlFor={`lot-${lot.id}`} className="cursor-pointer text-sm text-slate-700">
                        <span className="font-semibold">{lot.id_lot}</span> — {lot.type_ressource}
                      </label>
                      <p className="mt-1 text-xs text-slate-500">
                        Disponible : {disponible.toLocaleString("fr-FR")}
                        {lot.fournisseur_nom ? ` · Fournisseur : ${lot.fournisseur_nom}` : ""}
                        {lot.etat !== "CONFORME" ? ` · ${lot.etat_label}` : ""}
                      </p>
                      {selectionne && (
                        <div className="mt-2 max-w-xs">
                          <label htmlFor={`quantite-lot-${lot.id}`} className="text-xs font-semibold text-slate-600">
                            Quantité affectée
                          </label>
                          <input
                            id={`quantite-lot-${lot.id}`}
                            type="number"
                            min="0.01"
                            max={disponible}
                            step="0.01"
                            required
                            className={`${input} mt-1`}
                            value={quantitesRessources[resourceId] || ""}
                            onChange={(event) => changerQuantiteRessource(resourceId, event.target.value)}
                          />
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
        <p className="mt-2 text-xs text-slate-500">
          Les quantités affectées doivent couvrir les produits et quantités des demandes sélectionnées.
        </p>
      </fieldset>

      <label htmlFor="itineraire" className="mt-5 block text-sm font-semibold">Itinéraire optimisé</label>
      <textarea
        id="itineraire"
        required
        rows={5}
        className={`${input} mt-1`}
        value={itineraire}
        onChange={(event) => setItineraire(event.target.value)}
        placeholder="Décrivez l’itinéraire prévu"
      />

      {erreurs.length > 0 && (
        <div role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-600">
          {erreurs.map((erreur) => <p key={erreur}>{erreur}</p>)}
        </div>
      )}

      <div className="mt-8 flex justify-end gap-3">
        <Link to="/logistique" className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">
          Retour
        </Link>
        <button className="rounded-xl bg-emerald-600 px-6 py-2.5 font-semibold text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700">
          Enregistrer
        </button>
      </div>
    </form>
  );
}
