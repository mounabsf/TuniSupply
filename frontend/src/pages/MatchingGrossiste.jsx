import { useState } from "react";
import { Search } from "lucide-react";
import { ApiError, recommanderGrossistes } from "../api/fournisseurs";
import StatutBadge from "../components/StatutBadge";

const GOUVERNORATS = [
  "Ariana", "Béja", "Ben Arous", "Bizerte", "Gabès", "Gafsa", "Jendouba", "Kairouan", "Kasserine",
  "Kébili", "Le Kef", "Mahdia", "Manouba", "Médenine", "Monastir", "Nabeul", "Sfax", "Sidi Bouzid",
  "Siliana", "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan",
];

const CRITERES = [
  ["distance", "Distance"],
  ["fiabilite", "Fiabilité"],
  ["capacite", "Capacité"],
];

const inputClasses =
  "w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm text-slate-800 outline-none transition " +
  "focus:border-emerald-500 focus:ring-4 focus:ring-emerald-100";

const nombre = (n) => Number(n).toLocaleString("fr-FR", { maximumFractionDigits: 2 });

function Field({ label, error, children }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-semibold text-slate-800">{label}</span>
      {children}
      {error && <span className="mt-1 block text-sm text-rose-600">{error}</span>}
    </label>
  );
}

function BarreCritere({ label, valeur }) {
  return (
    <div>
      <div className="flex justify-between text-xs text-slate-500">
        <span>{label}</span>
        <span className="font-semibold text-slate-800">{valeur} %</span>
      </div>
      <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-200"
           role="progressbar" aria-label={label} aria-valuenow={valeur} aria-valuemin={0} aria-valuemax={100}>
        <div className="h-full rounded-full bg-emerald-600" style={{ width: `${valeur}%` }} />
      </div>
    </div>
  );
}

function CarteGrossiste({ g }) {
  const meilleur = g.rang === 1;
  return (
    <article className={`rounded-2xl bg-white p-5 shadow-sm ${meilleur ? "ring-2 ring-emerald-600" : ""}`}>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 items-start gap-4">
          <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-sm font-bold ${
            meilleur ? "bg-emerald-600 text-white" : "bg-brand-cream text-slate-800"}`}>
            {g.rang}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate font-semibold text-slate-800">{g.nom}</h2>
              {meilleur && (
                <span className="rounded-full bg-emerald-100 px-3 py-0.5 text-xs font-semibold text-emerald-800">
                  Recommandé
                </span>
              )}
              <StatutBadge statut={g.statut} />
            </div>
            <p className="mt-0.5 text-sm text-slate-600">
              {g.zone_couverte} — capacité {nombre(g.capacite_livraison)}
            </p>
            <p className="mt-0.5 text-xs text-slate-500">
              {g.distance_km == null ? "Distance inconnue" : g.distance_km === 0 ? "Même zone" : `≈ ${g.distance_km} km`}
              {" · "}
              {g.score_fiabilite == null
                ? "Aucune livraison enregistrée"
                : `Fiabilité ${g.score_fiabilite} % sur ${g.nb_livraisons} livraison${g.nb_livraisons > 1 ? "s" : ""}`}
            </p>
          </div>
        </div>
        <div className="text-right">
          <p className="font-serif text-3xl font-bold text-slate-800">{g.score}<span className="text-base text-slate-500"> / 100</span></p>
          <p className="text-xs text-slate-500">Score de compatibilité</p>
        </div>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        {CRITERES.map(([cle, label]) => (
          <BarreCritere key={cle} label={label} valeur={g.criteres[cle]} />
        ))}
      </div>
    </article>
  );
}

export default function MatchingGrossiste() {
  const [values, setValues] = useState({ zone: "", quantite: "" });
  const [errors, setErrors] = useState({});
  const [globalError, setGlobalError] = useState("");
  const [loading, setLoading] = useState(false);
  const [resultat, setResultat] = useState(null);

  const change = (e) => setValues((v) => ({ ...v, [e.target.name]: e.target.value }));
  const border = (name) => (errors[name] ? "border-rose-600" : "border-slate-200 focus:border-emerald-600");

  function validate() {
    const e = {};
    if (!values.zone.trim()) e.zone = "Indiquez la zone du commerçant.";
    if (!(Number(values.quantite) > 0)) e.quantite = "Saisissez une quantité supérieure à 0.";
    return e;
  }

  async function submit(event) {
    event.preventDefault();
    const found = validate();
    setErrors(found);
    setGlobalError("");
    if (Object.keys(found).length) return;

    setLoading(true);
    try {
      setResultat(await recommanderGrossistes({ zone: values.zone.trim(), quantite: values.quantite }));
    } catch (err) {
      setResultat(null);
      if (err instanceof ApiError && err.fields) {
        const fromApi = {};
        for (const key of ["zone", "quantite"]) {
          if (err.fields[key]) fromApi[key] = err.fields[key][0];
        }
        setErrors(fromApi);
      }
      setGlobalError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-slate-800">Trouver un grossiste</h1>
          <p className="text-slate-500">
            Les grossistes actifs sont classés selon la distance, la fiabilité de leurs livraisons et leur capacité.
          </p>
        </div>
      </div>

      <form onSubmit={submit} noValidate className="mt-6 rounded-3xl bg-white p-6 shadow-xl shadow-slate-200/60">
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Zone du commerçant" error={errors.zone}>
            <input name="zone" list="gouvernorats" value={values.zone} onChange={change} placeholder="Ex. Sfax"
                   className={`${inputClasses} ${border("zone")}`} />
            <datalist id="gouvernorats">
              {GOUVERNORATS.map((g) => <option key={g} value={g} />)}
            </datalist>
          </Field>
          <Field label="Quantité demandée" error={errors.quantite}>
            <input name="quantite" type="number" min="0" step="0.01" inputMode="decimal"
                   value={values.quantite} onChange={change} placeholder="Quantité"
                   className={`${inputClasses} ${border("quantite")}`} />
          </Field>
        </div>

        {globalError && !Object.keys(errors).length && (
          <p role="alert" className="mt-5 rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-600">{globalError}</p>
        )}

        <div className="mt-6 flex justify-end">
          <button type="submit" disabled={loading}
                  className="inline-flex items-center gap-2 rounded-2xl bg-emerald-600 px-5 py-3 font-semibold text-white shadow-lg shadow-emerald-600/30 transition hover:-translate-y-0.5 hover:bg-emerald-700 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-60">
            <Search size={18} />
            {loading ? "Recherche…" : "Trouver le meilleur grossiste"}
          </button>
        </div>
      </form>

      {resultat && (
        <div className="mt-6 space-y-3">
          {resultat.recommandations.length === 0 ? (
            <p className="rounded-3xl bg-white p-8 text-center text-sm text-slate-500 shadow-lg shadow-slate-200/60">
              Aucun grossiste disponible pour cette quantité.
            </p>
          ) : (
            resultat.recommandations.map((g) => <CarteGrossiste key={g.id} g={g} />)
          )}

          {resultat.exclus.length > 0 && (
            <details className="rounded-3xl bg-white p-5 text-sm shadow-lg shadow-slate-200/60">
              <summary className="cursor-pointer font-medium text-slate-800">
                {resultat.exclus.length} grossiste{resultat.exclus.length > 1 ? "s" : ""} écarté{resultat.exclus.length > 1 ? "s" : ""}
              </summary>
              <ul className="mt-3 space-y-1.5 text-slate-600">
                {resultat.exclus.map((x) => (
                  <li key={x.id}><span className="font-medium text-slate-800">{x.nom}</span> — {x.raison}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}
    </div>
  );
}