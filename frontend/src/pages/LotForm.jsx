
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api } from "../api.js";
import { AlertTriangle, Package, Save } from "lucide-react";

const input =
  "w-full rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm outline-none transition focus:border-orange-500 focus:ring-4 focus:ring-orange-100";

const TYPES = ["Farine", "Semoule", "Huile végétale", "Sucre", "Lait"];

const VIDE = {
  centre: "",
  id_lot: "",
  type_ressource: "",
  quantite_totale_lot: "",
  prix_achat_etat: "",
  date_peremption: "",
  conforme: true,
};

function Champ({ label, erreur, children }) {
  return (
    <div>
      <label className="block text-sm font-semibold text-stone-700">
        {label}
      </label>
      <div className="mt-1">{children}</div>
      {erreur && (
        <p className="mt-1 text-xs text-rose-600">{erreur}</p>
      )}
    </div>
  );
}

export default function LotForm() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [centres, setCentres] = useState([]);
  const [f, setF] = useState(VIDE);
  const [erreurs, setErreurs] = useState({});
  const [erreur, setErreur] = useState("");
  const [chargement, setChargement] = useState(Boolean(id));

  const preRemplissage = {
    centre: searchParams.get("centre") || "",
    id_lot: searchParams.get("id_lot") || "",
    type_ressource: searchParams.get("type_ressource") || "",
    quantite_totale_lot: searchParams.get("quantite_totale_lot") || "",
    date_peremption: searchParams.get("date_peremption") || "",
    conforme: searchParams.get("conforme") === "false" ? false : true,
  };

  useEffect(() => {
    let actif = true;

    const charger = async () => {
      try {
        const listeCentres = await api.get("/ressources/centres/");
        if (actif) setCentres(Array.isArray(listeCentres) ? listeCentres : []);

        if (id) {
          const lot = await api.get(`/ressources/lots/${id}/`);
          if (!actif) return;

          setF({
            centre: lot.centre,
            id_lot: lot.id_lot,
            type_ressource: lot.type_ressource,
            quantite_totale_lot: lot.quantite_totale_lot,
            prix_achat_etat: lot.prix_achat_etat,
            date_peremption: lot.date_peremption,
            conforme: lot.conforme,
          });
        } else {
          setF((ancien) => ({
            ...ancien,
            ...preRemplissage,
          }));
        }
      } catch {
        if (actif) {
          setErreur("Impossible de charger les informations du formulaire.");
        }
      } finally {
        if (actif) setChargement(false);
      }
    };

    charger();

    return () => {
      actif = false;
    };
  }, [id]);

  const maj = (champ) => (e) => {
    const valeur =
      e.target.type === "checkbox"
        ? e.target.checked
        : e.target.value;

    setF((ancien) => ({ ...ancien, [champ]: valeur }));
    setErreurs((ancien) => ({ ...ancien, [champ]: "" }));
  };

  const envoyer = async (e) => {
    e.preventDefault();
    setErreurs({});
    setErreur("");

    try {
      if (id) {
        await api.put(`/ressources/lots/${id}/`, f);
      } else {
        await api.post("/ressources/lots/", f);
      }

      navigate("/ressources", {
        state: {
          message: id
            ? "Le lot a bien été modifié."
            : "Le lot a bien été ajouté.",
        },
      });
    } catch (err) {
      const parChamp = {};

      for (const [cle, val] of Object.entries(err || {})) {
        if (cle !== "detail" && cle !== "non_field_errors") {
          parChamp[cle] = [].concat(val).join(" ");
        }
      }

      setErreurs(parChamp);
      setErreur(
        err?.detail ||
          [].concat(err?.non_field_errors || []).join(" ") ||
          (Object.keys(parChamp).length
            ? ""
            : "Vérifiez les champs du formulaire.")
      );
    }
  };

  const quantiteNum = parseFloat(f.quantite_totale_lot);
  const prixNum = parseFloat(f.prix_achat_etat);

  const valeur =
    Number.isFinite(quantiteNum) && Number.isFinite(prixNum)
      ? quantiteNum * prixNum
      : null;

  if (chargement) {
    return (
      <div className="rounded-3xl bg-white p-10 text-center text-stone-500">
        Chargement du formulaire…
      </div>
    );
  }

  return (
    <form
      onSubmit={envoyer}
      className="mx-auto max-w-3xl rounded-3xl border border-stone-100 bg-white p-6 shadow-sm md:p-8"
    >
      <div className="mb-7 flex items-center gap-4">
        <div className="grid h-12 w-12 place-items-center rounded-2xl bg-orange-50 text-orange-700">
          <Package size={24} />
        </div>
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-orange-700">
            Gestion des ressources
          </p>
          <h1 className="text-2xl font-extrabold text-stone-800">
            {id ? `Modifier le lot #${id}` : "Ajouter un lot"}
          </h1>
          <p className="mt-1 text-sm text-stone-500">
            Renseignez les informations du lot de ressources.
          </p>
        </div>
      </div>

      {!id && (f.type_ressource || f.id_lot || f.centre) && (
        <div className="mb-5 flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          <AlertTriangle size={19} className="mt-0.5 shrink-0" />
          <div>
            <p className="font-bold">Formulaire prérempli</p>
            <p className="mt-1 text-xs">
              Certaines informations ont été récupérées depuis une alerte ou une incohérence. Vérifiez-les avant l'enregistrement.
            </p>
          </div>
        </div>
      )}

      <div className="space-y-5">
        <Champ label="Centre de distribution" erreur={erreurs.centre}>
          <select
            required
            className={input}
            value={f.centre}
            onChange={maj("centre")}
          >
            <option value="">-- Choisir un centre --</option>
            {centres.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nom}
              </option>
            ))}
          </select>
        </Champ>

        <div className="grid gap-5 sm:grid-cols-2">
          <Champ
            label="Type de ressource"
            erreur={erreurs.type_ressource}
          >
            <input
              required
              list="types-ressources"
              maxLength={100}
              className={input}
              value={f.type_ressource}
              onChange={maj("type_ressource")}
              placeholder="Ex. Farine"
            />
            <datalist id="types-ressources">
              {TYPES.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </Champ>

          <Champ label="Numéro de lot" erreur={erreurs.id_lot}>
            <input
              required
              maxLength={50}
              className={input}
              value={f.id_lot}
              onChange={maj("id_lot")}
              placeholder="Ex. TUN-F-001"
            />
          </Champ>
        </div>

        <div className="grid gap-5 sm:grid-cols-2">
          <Champ
            label="Quantité totale du lot"
            erreur={erreurs.quantite_totale_lot}
          >
            <input
              required
              type="number"
              min="0.01"
              step="0.01"
              className={input}
              value={f.quantite_totale_lot}
              onChange={maj("quantite_totale_lot")}
              placeholder="Ex. 1500"
            />
          </Champ>

          <Champ
            label="Prix d'achat unitaire (DT)"
            erreur={erreurs.prix_achat_etat}
          >
            <input
              required
              type="number"
              min="0"
              step="0.001"
              className={input}
              value={f.prix_achat_etat}
              onChange={maj("prix_achat_etat")}
              placeholder="Ex. 2.500"
            />
          </Champ>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-orange-50 px-5 py-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-orange-800">
              Valeur d'achat du lot
            </p>
            <p className="mt-1 text-xs text-stone-500">
              Quantité × prix d'achat unitaire
            </p>
          </div>
          <p className="text-2xl font-extrabold tabular-nums text-orange-800">
            {valeur === null
              ? "—"
              : `${valeur.toLocaleString("fr-FR", {
                  minimumFractionDigits: 3,
                  maximumFractionDigits: 3,
                })} DT`}
          </p>
        </div>

        <Champ label="Date de péremption" erreur={erreurs.date_peremption}>
          <input
            required
            type="date"
            className={input}
            value={f.date_peremption}
            onChange={maj("date_peremption")}
          />
        </Champ>

        <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-stone-100 p-4 text-sm font-semibold text-stone-700">
          <input
            type="checkbox"
            checked={f.conforme}
            onChange={maj("conforme")}
            className="h-4 w-4 accent-orange-700"
          />
          Lot conforme aux normes
        </label>
      </div>

      {erreur && (
        <p role="alert" className="mt-5 rounded-xl bg-rose-50 p-3 text-sm text-rose-700">
          {erreur}
        </p>
      )}

      <div className="mt-8 flex flex-wrap justify-end gap-3">
        <Link
          to="/ressources"
          className="rounded-xl border border-stone-200 px-5 py-3 text-sm font-bold text-stone-600 hover:bg-stone-50"
        >
          Annuler
        </Link>
        <button
          type="submit"
          className="inline-flex items-center gap-2 rounded-xl bg-orange-700 px-6 py-3 text-sm font-bold text-white shadow-lg shadow-orange-900/15 hover:bg-orange-800"
        >
          <Save size={17} />
          Enregistrer
        </button>
      </div>
    </form>
  );
}
