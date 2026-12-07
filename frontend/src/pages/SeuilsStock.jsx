import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, Pencil, Trash2 } from "lucide-react";
import { api } from "../api.js";
import ConfirmModal from "../components/ConfirmModal.jsx";
import Toast from "../components/Toast.jsx";
import { fmtNombre, normaliser } from "../niveaux.js";

const input = "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 outline-none transition focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";
const VIDE = { type_ressource: "", seuil_critique: "" };

export default function SeuilsStock() {
  const formRef = useRef(null);
  const [seuils, setSeuils] = useState([]);
  const [typesLots, setTypesLots] = useState([]); // types de ressource présents dans les lots
  const [f, setF] = useState(VIDE);
  const [enEdition, setEnEdition] = useState(null);
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState("");
  const [succes, setSucces] = useState("");
  const [aSupprimer, setASupprimer] = useState(null);
  const [occupe, setOccupe] = useState(false);

  const charger = useCallback(
    () =>
      Promise.all([api.get("/ressources/seuils/"), api.get("/ressources/lots/")])
        .then(([listeSeuils, lots]) => {
          setSeuils(listeSeuils);
          const types = new Map();
          lots.forEach((l) => {
            const cle = normaliser(l.type_ressource);
            if (!types.has(cle)) types.set(cle, l.type_ressource.trim());
          });
          setTypesLots([...types.entries()].map(([cle, nom]) => ({ cle, nom })));
        })
        .catch(() => setErreur("Impossible de charger les seuils.")),
    []
  );

  useEffect(() => {
    charger();
  }, [charger]);

  useEffect(() => {
    if (!succes) return;
    const minuteur = setTimeout(() => setSucces(""), 4000);
    return () => clearTimeout(minuteur);
  }, [succes]);

  // Types présents dans les lots mais sans seuil : on les propose en un clic
  const dejaSurveilles = new Set(seuils.map((s) => normaliser(s.type_ressource)));
  const suggestions = typesLots.filter((t) => !dejaSurveilles.has(t.cle));

  const maj = (champ) => (e) => setF({ ...f, [champ]: e.target.value });

  const annuler = () => {
    setEnEdition(null);
    setF(VIDE);
    setErreurs({});
    setErreur("");
  };

  const modifier = (s) => {
    setEnEdition(s.id);
    setF({ type_ressource: s.type_ressource, seuil_critique: s.seuil_critique });
    setErreurs({});
    setErreur("");
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const envoyer = async (e) => {
    e.preventDefault();
    setErreurs({});
    setErreur("");
    try {
      if (enEdition) await api.put(`/ressources/seuils/${enEdition}/`, f);
      else await api.post("/ressources/seuils/", f);
      setSucces(enEdition ? `Le seuil de ${f.type_ressource.trim()} a bien été modifié.` : `Le seuil de ${f.type_ressource.trim()} a bien été ajouté.`);
      annuler();
      charger();
    } catch (err) {
      // DRF renvoie { champ: ["message"] } pour les erreurs de validation
      const parChamp = {};
      for (const [cle, val] of Object.entries(err || {})) {
        if (cle !== "detail" && cle !== "non_field_errors") parChamp[cle] = [].concat(val).join(" ");
      }
      setErreurs(parChamp);
      setErreur(err?.detail || (Object.keys(parChamp).length ? "" : "Vérifiez les champs du formulaire."));
    }
  };

  const confirmerSuppression = async () => {
    const s = aSupprimer;
    setOccupe(true);
    try {
      await api.delete(`/ressources/seuils/${s.id}/`);
      setSucces(`Le seuil de ${s.type_ressource} a bien été supprimé.`);
      if (enEdition === s.id) annuler();
      charger();
    } catch (err) {
      setErreur(err?.detail || "Suppression impossible.");
    } finally {
      setOccupe(false);
      setASupprimer(null);
    }
  };

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Seuils de <em>pénurie</em></h1>
          <p className="text-slate-500">
            Quantité minimale à conserver pour chaque type de ressource, tous centres confondus.
          </p>
        </div>
        <Link to="/ressources/alertes" className="btn-primary inline-flex items-center gap-2">
          <Bell size={18} /> Voir les alertes
        </Link>
      </div>

      {erreur && <p className="mt-4 rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}

      {/* ===== Formulaire ajout / modification ===== */}
      <form ref={formRef} onSubmit={envoyer} className="mt-6 rounded-3xl bg-white p-6 shadow-xl shadow-slate-200/60">
        <h2 className="text-xl font-extrabold text-slate-800">
          {enEdition ? "Modifier le seuil" : "Définir un seuil"}
        </h2>

        <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-start">
          <div>
            <label className="block text-sm font-semibold">Type de ressource</label>
            <input
              required
              list="types-surveilles"
              maxLength={100}
              className={`${input} mt-1`}
              value={f.type_ressource}
              onChange={maj("type_ressource")}
              placeholder="Ex. Farine"
            />
            <datalist id="types-surveilles">
              {typesLots.map((t) => <option key={t.cle} value={t.nom} />)}
            </datalist>
            {erreurs.type_ressource && <p className="mt-1 text-xs text-rose-600">{erreurs.type_ressource}</p>}
          </div>

          <div>
            <label className="block text-sm font-semibold">Seuil critique</label>
            <input
              required
              type="number"
              min="0.01"
              step="0.01"
              className={`${input} mt-1`}
              value={f.seuil_critique}
              onChange={maj("seuil_critique")}
              placeholder="Ex. 5000"
            />
            {erreurs.seuil_critique && <p className="mt-1 text-xs text-rose-600">{erreurs.seuil_critique}</p>}
          </div>

          <div className="flex gap-3 sm:mt-6">
            {enEdition && (
              <button type="button" onClick={annuler} className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50">
                Annuler
              </button>
            )}
            <button className="rounded-xl bg-emerald-600 px-6 py-2.5 font-semibold text-white shadow-lg shadow-emerald-600/30 hover:bg-emerald-700">
              {enEdition ? "Enregistrer" : "Ajouter"}
            </button>
          </div>
        </div>

        {suggestions.length > 0 && !enEdition && (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">Sans seuil pour l'instant</span>
            {suggestions.map((t) => (
              <button
                type="button"
                key={t.cle}
                onClick={() => setF({ type_ressource: t.nom, seuil_critique: "" })}
                className="rounded-full bg-amber-100 px-3 py-1 text-xs font-bold text-amber-700 hover:bg-amber-400/40"
              >
                + {t.nom}
              </button>
            ))}
          </div>
        )}
      </form>

      {/* ===== Liste des seuils ===== */}
      <div className="mt-6 overflow-x-auto rounded-3xl bg-white shadow-lg shadow-slate-200/60">
        {seuils.length === 0 ? (
          <p className="p-10 text-center text-slate-400">Aucun seuil défini pour le moment.</p>
        ) : (
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-xs uppercase tracking-wide text-slate-400">
                <th className="px-5 py-4 font-semibold">Type de ressource</th>
                <th className="px-5 py-4 text-right font-semibold">Seuil critique</th>
                <th className="px-5 py-4 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {seuils.map((s) => (
                <tr key={s.id} className="border-b border-slate-100 last:border-0">
                  <td className="px-5 py-4 font-bold text-slate-800">{s.type_ressource}</td>
                  <td className="px-5 py-4 text-right font-semibold text-slate-800">{fmtNombre(s.seuil_critique)}</td>
                  <td className="px-5 py-4">
                    <div className="flex justify-end gap-2">
                      <button onClick={() => modifier(s)} className="inline-flex items-center gap-1 rounded-xl border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-600 hover:bg-slate-50">
                        <Pencil size={14} /> Modifier
                      </button>
                      <button onClick={() => setASupprimer(s)} className="inline-flex items-center gap-1 rounded-xl bg-rose-50 px-3 py-1.5 text-sm font-semibold text-rose-600 hover:bg-rose-100">
                        <Trash2 size={14} /> Supprimer
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {aSupprimer && (
        <ConfirmModal
          titre="Supprimer ce seuil ?"
          occupe={occupe}
          onConfirm={confirmerSuppression}
          onCancel={() => setASupprimer(null)}
        >
          <p>
            Le seuil critique de <strong className="text-slate-800">{aSupprimer.type_ressource}</strong> ({fmtNombre(aSupprimer.seuil_critique)})
            sera supprimé. Ce type de ressource ne sera plus surveillé : aucune alerte de pénurie ne sera générée pour lui.
          </p>
        </ConfirmModal>
      )}

      <Toast message={succes} />
    </div>
  );
}