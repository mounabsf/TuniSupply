import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api.js";
import { messagesErreur } from "../roles.js";

const input = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";

function dateLocale() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

function Champ({ label, children }) {
  return (
    <div>
      <label className="block text-sm font-semibold">{label}</label>
      <div className="mt-1">{children}</div>
    </div>
  );
}

export default function FournisseurLivraisonForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const aujourdHui = dateLocale();
  const [fournisseur, setFournisseur] = useState(null);
  const [centres, setCentres] = useState([]);
  const [form, setForm] = useState({
    centre: "",
    id_lot: "",
    type_ressource: "",
    quantite_livree: "",
    prix_achat_etat: "",
    date_peremption: "",
    date_prevue: aujourdHui,
    date_livraison: aujourdHui,
    conforme: true,
  });
  const [erreurs, setErreurs] = useState([]);
  const [erreurChargement, setErreurChargement] = useState("");
  const [envoi, setEnvoi] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([
      api.get(`/fournisseurs/${id}/`),
      api.get("/ressources/centres/"),
    ])
      .then(([supplier, listeCentres]) => {
        if (!active) return;
        setFournisseur(supplier);
        setCentres(listeCentres);
      })
      .catch((err) => {
        if (active) setErreurChargement(messagesErreur(err).join(" "));
      });
    return () => { active = false; };
  }, [id]);

  const maj = (champ) => (event) => {
    const value = champ === "conforme" ? event.target.checked : event.target.value;
    setForm((current) => ({ ...current, [champ]: value }));
  };

  const fournisseurIndisponible = fournisseur
    && (fournisseur.est_archive || ["SUSPENDU", "INACTIF"].includes(fournisseur.statut));

  const envoyer = async (event) => {
    event.preventDefault();
    setErreurs([]);
    setEnvoi(true);
    try {
      await api.post(`/fournisseurs/${id}/livraisons/`, {
        ...form,
        centre: Number(form.centre),
      });
      navigate(`/fournisseurs/${id}/livraisons`);
    } catch (err) {
      setErreurs(messagesErreur(err));
    } finally {
      setEnvoi(false);
    }
  };

  if (erreurChargement) {
    return <p role="alert" className="rounded-2xl bg-rose-50 p-4 text-sm text-rose-600">{erreurChargement}</p>;
  }

  return (
    <form onSubmit={envoyer} className="mx-auto max-w-2xl rounded-3xl bg-white p-8 shadow-xl shadow-slate-200/60">
      <h1 className="text-2xl font-extrabold text-slate-800">Enregistrer une réception fournisseur</h1>
      <p className="mt-2 text-sm text-slate-500">
        {fournisseur ? `${fournisseur.nom} · ` : ""}La réception crée un lot au centre choisi et met à jour la fiabilité du fournisseur.
      </p>
      {fournisseurIndisponible && (
        <p role="alert" className="mt-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-800">
          Ce fournisseur ne peut pas enregistrer de nouvelle livraison.
        </p>
      )}

      <div className="mt-6 grid gap-4 sm:grid-cols-2">
        <Champ label="Centre de distribution">
          <select required className={input} value={form.centre} onChange={maj("centre")}>
            <option value="">-- Choisir un centre --</option>
            {centres.map((centre) => <option key={centre.id} value={centre.id}>{centre.nom}</option>)}
          </select>
        </Champ>
        <Champ label="Numéro de lot">
          <input required maxLength={50} className={input} value={form.id_lot} onChange={maj("id_lot")} />
        </Champ>
        <Champ label="Type de ressource">
          <input required maxLength={100} className={input} placeholder="Ex. Sucre" value={form.type_ressource} onChange={maj("type_ressource")} />
        </Champ>
        <Champ label="Quantité reçue">
          <input required type="number" min="0.01" step="0.01" className={input} value={form.quantite_livree} onChange={maj("quantite_livree")} />
        </Champ>
        <Champ label="Prix d’achat par unité">
          <input required type="number" min="0" step="0.001" className={input} value={form.prix_achat_etat} onChange={maj("prix_achat_etat")} />
        </Champ>
        <Champ label="Date de péremption">
          <input required type="date" className={input} value={form.date_peremption} onChange={maj("date_peremption")} />
        </Champ>
        <Champ label="Date prévue">
          <input required type="date" className={input} value={form.date_prevue} onChange={maj("date_prevue")} />
        </Champ>
        <Champ label="Date de réception">
          <input required type="date" className={input} value={form.date_livraison} onChange={maj("date_livraison")} />
        </Champ>
      </div>

      <label className="mt-5 flex items-start gap-3 rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
        <input type="checkbox" checked={form.conforme} onChange={maj("conforme")} className="mt-0.5 h-4 w-4 accent-emerald-600" />
        <span>
          Réception conforme
          <span className="mt-1 block text-xs text-slate-500">
            Les lots non conformes sont enregistrés pour l’historique, mais ne peuvent pas être affectés aux opérations.
          </span>
        </span>
      </label>

      {erreurs.length > 0 && (
        <div role="alert" className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-600">
          {erreurs.map((erreur) => <p key={erreur}>{erreur}</p>)}
        </div>
      )}

      <div className="mt-8 flex justify-end gap-3">
        <Link to={`/fournisseurs/${id}/livraisons`} className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">
          Annuler
        </Link>
        <button disabled={envoi || centres.length === 0 || !fournisseur || fournisseurIndisponible} className="rounded-xl bg-emerald-600 px-6 py-2.5 font-semibold text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700 disabled:opacity-60">
          {envoi ? "Enregistrement…" : "Enregistrer la réception"}
        </button>
      </div>
    </form>
  );
}
