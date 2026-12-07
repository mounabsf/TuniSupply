import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { X } from "lucide-react";
import SelecteurPhotos from "../components/SelecteurPhotos.jsx";
import { MAX_PHOTOS } from "../photos.js";
import { api } from "../api.js";
import { useAuth } from "../auth/context.js";
import { TYPES } from "../anomaliesConfig.js";

const input = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";

export default function AnomalieForm() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const { id } = useParams();            // présent : on MODIFIE le signalement #id
  const [commerces, setCommerces] = useState([]);
  const [commerce, setCommerce] = useState("");
  const [type, setType] = useState("PRIX_ABUSIF");
  const [description, setDescription] = useState("");
  const [erreur, setErreur] = useState("");
  const [photos, setPhotos] = useState([]);          // photos déjà enregistrées (modification)
  const [nouvelles, setNouvelles] = useState([]);    // fichiers choisis, envoyés à l'enregistrement
  const [enCours, setEnCours] = useState(false);

  useEffect(() => {
    api.get("/commerces/").then(setCommerces).catch(() => setErreur("Impossible de charger les commerces."));
  }, []);

  useEffect(() => {
    if (!id) return;
    api.get(`/signalements/${id}/`)
      .then((s) => {
        setType(s.type_anomalie);
        setCommerce(s.commerce ? String(s.commerce) : "");
        setDescription(s.description);
        setPhotos(s.photos || []);
      })
      .catch(() => setErreur("Impossible de charger ce signalement."));
  }, [id]);

  const retirerPhoto = async (photo) => {
    setErreur("");
    try {
      await api.delete(`/signalements/${id}/photos/${photo.id}/`);
      setPhotos((l) => l.filter((p) => p.id !== photo.id));
    } catch (err) {
      setErreur(err.detail || "Suppression de la photo impossible.");
    }
  };

  const envoyer = async (e) => {
    e.preventDefault();
    setErreur("");
    setEnCours(true);
    let cible = id;
    try {
      const data = { commerce: commerce || null, type_anomalie: type, description };
      if (id) await api.patch(`/signalements/${id}/`, data);
      else cible = (await api.post("/signalements/", data)).id;
    } catch (err) {
      setErreur(err.description?.[0] || err.detail || "Vérifiez les champs du formulaire.");
      setEnCours(false);
      return;
    }
    // le signalement est enregistré ; on envoie ensuite les photos (en une seule requête)
    if (nouvelles.length) {
      try {
        const fd = new FormData();
        nouvelles.forEach((f) => fd.append("images", f));
        await api.upload(`/signalements/${cible}/photos/`, fd);
      } catch (err) {
        navigate(`/anomalies/${cible}`, {
          state: { avertissement: `Signalement enregistré, mais les photos n'ont pas pu être envoyées : ${err.detail || "erreur"}. Vous pouvez les rajouter via « Modifier ».` },
        });
        return;
      }
    }
    navigate("/anomalies");
  };

  return (
    <form onSubmit={envoyer} className="mx-auto max-w-2xl rounded-3xl bg-white p-8 shadow-xl shadow-slate-200/60">
      <h1 className="text-2xl font-extrabold text-slate-800">{id ? `Modifier le signalement #${id}` : "Nouveau signalement"}</h1>
      <p className="mt-1 text-sm text-slate-500">Signalez un prix abusif, un stockage excessif ou un produit périmé.</p>

      <label className="mt-6 block text-sm font-semibold">Type d'anomalie</label>
      <select className={`${input} mt-1`} value={type} onChange={(e) => setType(e.target.value)}>
        {TYPES.filter(([code]) => code).map(([code, label]) => (
          <option key={code} value={code}>{label}</option>
        ))}
      </select>

      <label className="mt-5 block text-sm font-semibold">Commerce ciblé</label>
      <select required={user?.role === "COMMERCANT"} className={`${input} mt-1`} value={commerce} onChange={(e) => setCommerce(e.target.value)}>
        {user?.role !== "COMMERCANT" && <option value="">-- Aucun / inconnu --</option>}
        {commerces.map((c) => (
          <option key={c.id} value={c.id}>{c.nom_boutique} ({c.zone_nom})</option>
        ))}
      </select>
      <p className="mt-1 text-xs text-slate-400">
        Une alerte de zone n'est générée que si un commerce est indiqué.
      </p>

      <label className="mt-5 block text-sm font-semibold">Description</label>
      <textarea
        required rows={5} className={`${input} mt-1`} value={description}
        placeholder="Décrivez précisément ce que vous avez constaté…"
        onChange={(e) => setDescription(e.target.value)}
      />

      <label className="mt-5 block text-sm font-semibold">Photos de preuve <span className="font-normal text-slate-400">(facultatif)</span></label>
      {photos.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-3">
          {photos.map((ph) => (
            <div key={ph.id} className="relative h-24 w-24 overflow-hidden rounded-xl border border-slate-200">
              <img src={ph.url} alt="Photo de preuve" className="h-full w-full object-cover" />
              <button type="button" aria-label="Supprimer cette photo" onClick={() => retirerPhoto(ph)}
                className="absolute right-1 top-1 grid h-6 w-6 place-items-center rounded-full bg-slate-900/70 text-white hover:bg-rose-600">
                <X size={14} />
              </button>
            </div>
          ))}
        </div>
      )}
      <div className="mt-2">
        <SelecteurPhotos fichiers={nouvelles} onChange={setNouvelles} restant={MAX_PHOTOS - photos.length}
          onErreur={setErreur} />
      </div>

      {erreur && <p className="mt-4 rounded-xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      <div className="mt-8 flex justify-end gap-3">
        <Link to="/anomalies" className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">Annuler</Link>
        <button disabled={enCours} className="rounded-xl bg-emerald-600 px-6 py-2.5 font-semibold text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700 disabled:opacity-60">
          {enCours ? "Enregistrement…" : "Enregistrer"}
        </button>
      </div>
    </form>
  );
}
