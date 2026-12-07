import { useEffect, useState } from "react";
import { MapPin, Store, Truck, Flame, ChevronRight, Unlink } from "lucide-react";
import { api } from "../api.js";
import CarteRegroupement from "../components/CarteRegroupement.jsx";
import { COULEURS } from "../components/mapConstants.js";

const fmt = (n) => Number(n).toLocaleString("fr-FR");

/* ---------- Calcul de tournée ---------- */

function distanceKm(a, b) {
  const R = 6371.0088;
  const rad = (x) => (x * Math.PI) / 180;
  const dLat = rad(b.latitude - a.latitude);
  const dLng = rad(b.longitude - a.longitude);
  const h =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(dLng / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}

/* Plus proche voisin : part du premier commerce, va toujours au plus proche non visité */
function calculerTournee(commerces) {
  if (commerces.length === 0) return { ordre: [], total: 0 };
  const restants = [...commerces];
  const ordre = [restants.shift()];
  let total = 0;
  while (restants.length) {
    const dernier = ordre[ordre.length - 1];
    let meilleur = 0;
    let dMin = Infinity;
    restants.forEach((c, i) => {
      const d = distanceKm(dernier, c);
      if (d < dMin) {
        dMin = d;
        meilleur = i;
      }
    });
    total += dMin;
    ordre.push(restants.splice(meilleur, 1)[0]);
  }
  return { ordre, total };
}

/* ---------- Petits composants ---------- */

function Stat({ valeur, label }) {
  return (
    <div className="rounded-2xl bg-white/85 px-4 py-2.5 shadow-lg shadow-black/10 backdrop-blur-md">
      <p className="text-2xl font-extrabold leading-none text-[#3b2417]">{valeur}</p>
      <p className="mt-1 text-[11px] font-medium text-slate-500">{label}</p>
    </div>
  );
}

function Produits({ produits, clair }) {
  const max = Math.max(...produits.map((p) => Number(p.quantite_totale)), 1);
  return (
    <ul className="space-y-3">
      {produits.map((p) => (
        <li key={p.produit_id}>
          <div className="flex items-baseline justify-between text-sm">
            <span className={clair ? "text-white/90" : "font-medium text-slate-700"}>{p.produit_nom}</span>
            <span className={`font-bold tabular-nums ${clair ? "text-white" : "text-[#75452f]"}`}>
              {fmt(p.quantite_totale)}
            </span>
          </div>
          <div className={`mt-1.5 h-1.5 rounded-full ${clair ? "bg-white/15" : "bg-slate-100"}`}>
            <div
              className={`h-full rounded-full ${clair ? "bg-amber-300" : "bg-[#75452f]"}`}
              style={{ width: `${(Number(p.quantite_totale) / max) * 100}%` }}
            />
          </div>
        </li>
      ))}
    </ul>
  );
}

/* ---------- Page ---------- */

export default function Regroupement() {
  const [rayon, setRayon] = useState(2);
  const [minimum, setMinimum] = useState(2);
  const [data, setData] = useState(null);
  const [erreur, setErreur] = useState("");
  const [tournee, setTournee] = useState(false);

  useEffect(() => {
    setErreur("");
    api.get(`/regroupement/?rayon_km=${rayon}&min_commerces=${minimum}`)
      .then(setData)
      .catch((e) => setErreur(e.erreur || e.detail || "Impossible de calculer le regroupement."));
  }, [rayon, minimum]);

  const tous = data?.groupes || [];
  // la couleur suit l'ordre de la carte, avant tout tri
  let k = 0;
  const colores = tous.map((g) => {
    if (g.isole) return { ...g, couleur: "#94a3b8", numero: 0 };
    const numero = k + 1;
    const couleur = COULEURS[k % COULEURS.length];
    k++;
    return { ...g, couleur, numero };
  });
  const isoles = colores.filter((g) => g.isole);
  const groupes = colores
    .filter((g) => !g.isole)
    .sort((a, b) => b.nombre_demandes - a.nombre_demandes || b.nombre_commerces - a.nombre_commerces);
  const [premier, ...autres] = groupes;

  // doit rester APRÈS la déclaration de "premier"
  const trajet = premier ? calculerTournee(premier.commerces) : null;

  const champ =
    "rounded-xl border border-black/5 bg-white px-3 py-2 text-sm outline-none focus:ring-4 focus:ring-amber-100";

  return (
    <div className="space-y-6">
      {/* En-tête + réglages */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-[#3b2417]">Regroupement par zone</h1>
          <p className="mt-1 max-w-xl text-sm text-slate-500">
            Les commerces voisins sont réunis pour organiser une seule tournée de livraison.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-5 rounded-2xl bg-white/70 px-5 py-3 backdrop-blur">
          <label htmlFor="rayon" className="text-xs font-semibold text-slate-600">
            Rayon : <span className="text-[#75452f]">{rayon} km</span>
            <input id="rayon" name="rayon" type="range" min="0.5" max="20" step="0.5" value={rayon}
              onChange={(e) => setRayon(Number(e.target.value))}
              className="mt-1.5 block w-40 accent-[#75452f]" />
          </label>
          <label htmlFor="minimum" className="text-xs font-semibold text-slate-600">
            Minimum par groupe
            <select id="minimum" name="minimum" className={`${champ} mt-1 block`}
              value={minimum} onChange={(e) => setMinimum(Number(e.target.value))}>
              {[2, 3, 4, 5, 6, 8, 10].map((n) => <option key={n} value={n}>{n} commerces</option>)}
            </select>
          </label>
        </div>
      </div>

      {erreur && <p className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {data?.message && <p className="rounded-2xl bg-amber-100 p-3 text-sm text-amber-800">{data.message}</p>}

      {data && !data.message && groupes.length === 0 && (
        <p className="rounded-3xl bg-white p-10 text-center text-slate-400">
          Aucun groupe avec ces réglages. Augmentez le rayon ou baissez le minimum de commerces.
        </p>
      )}

      {/* Priorité n°1 */}
      {premier && (
        <section className="overflow-hidden rounded-[2rem] bg-gradient-to-br from-[#4a2b1b] to-[#75452f] p-6 text-white shadow-xl shadow-[#75452f]/25 sm:p-8">
          <div className="grid gap-8 md:grid-cols-5">
            <div className="md:col-span-3">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-bold">
                <Flame size={14} className="text-amber-300" /> À livrer en premier
              </span>
              <h2 className="mt-4 text-2xl font-extrabold">Groupe {premier.numero}</h2>
              <p className="mt-1 text-sm text-white/70">
                {premier.nombre_demandes} demande(s) dans {premier.nombre_commerces} commerces voisins : une tournée suffit.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {premier.commerces.map((c) => (
                  <span key={c.id} className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs font-semibold">
                    <Store size={12} /> {c.nom}
                  </span>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setTournee((t) => !t)}
                className="mt-6 inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-bold text-[#4a2b1b] transition hover:bg-amber-50"
              >
                <Truck size={16} /> {tournee ? "Masquer la tournée" : "Planifier la tournée"}
              </button>

              {tournee && trajet && (
                <div className="mt-4 rounded-2xl bg-black/15 p-4 text-sm">
                  <p className="mb-3 text-xs font-semibold text-white/60">
                    Ordre de passage · distance estimée : {trajet.total.toFixed(1)} km
                  </p>
                  <ol className="space-y-2">
                    {trajet.ordre.map((c, i) => (
                      <li key={c.id} className="flex items-center gap-3">
                        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-amber-300 text-xs font-bold text-[#4a2b1b]">
                          {i + 1}
                        </span>
                        {c.nom}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
            </div>

            <div className="rounded-2xl bg-black/15 p-5 md:col-span-2">
              <p className="mb-4 text-xs font-semibold text-white/60">Quantités à préparer</p>
              <Produits produits={premier.produits} clair />
            </div>
          </div>
        </section>
      )}

      {/* Autres groupes, classés par priorité */}
      {autres.length > 0 && (
        <section>
          <h2 className="mb-3 text-lg font-bold text-[#3b2417]">Ensuite</h2>
          <div className="space-y-3">
            {autres.map((g, i) => (
              <details key={g.id} className="group rounded-2xl bg-white shadow-sm ring-1 ring-black/5 open:shadow-lg">
                <summary className="flex cursor-pointer list-none items-center gap-4 p-4">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-sm font-extrabold text-white"
                    style={{ background: g.couleur }}>
                    {i + 2}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="font-bold text-slate-800">Groupe {g.numero}</p>
                    <p className="truncate text-xs text-slate-500">
                      {g.commerces.map((c) => c.nom).join(", ")}
                    </p>
                  </div>
                  <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
                    {g.nombre_demandes} demande(s)
                  </span>
                  <ChevronRight size={18} className="text-slate-400 transition group-open:rotate-90" />
                </summary>
                <div className="border-t border-slate-100 p-5">
                  <Produits produits={g.produits} />
                </div>
              </details>
            ))}
          </div>
        </section>
      )}


      {/* Isolés */}
      {isoles.length > 0 && (
        <section className="rounded-[2rem] border-2 border-dashed border-[#d9c3a5] bg-[#f6ecdd]/70 p-5 sm:p-6">
          <div className="flex flex-wrap items-center gap-3">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#e9d5b8] text-[#75452f]">
              <Unlink size={20} />
            </span>
            <div className="flex-1">
              <h2 className="text-lg font-bold text-[#3b2417]">Commerces isolés</h2>
              <p className="text-sm text-[#8a6a52]">Aucun voisin dans ce rayon : livraison séparée.</p>
            </div>
            <span className="rounded-full bg-[#75452f] px-3.5 py-1.5 text-sm font-bold text-white">
              {isoles.length}
            </span>
          </div>

          <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {isoles.map((g) => {
              const c = g.commerces[0];
              return (
                <article key={g.id}
                  className="group rounded-2xl bg-white p-4 shadow-sm ring-1 ring-[#e9d5b8] transition hover:-translate-y-0.5 hover:shadow-lg hover:shadow-[#75452f]/10">
                  <div className="flex items-start gap-3">
                    <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[#f6ecdd] text-[#75452f]">
                      <Store size={18} />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate font-bold text-[#3b2417]">{c.nom}</p>
                      {c.adresse && (
                        <p className="flex items-center gap-1 truncate text-xs text-[#8a6a52]">
                          <MapPin size={12} /> {c.adresse}
                        </p>
                      )}
                    </div>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {g.produits.map((p) => (
                      <span key={p.produit_id}
                        className="rounded-lg bg-[#f6ecdd] px-2.5 py-1 text-xs font-semibold text-[#5b3622]">
                        {p.produit_nom} <b className="text-[#b4541f]">{fmt(p.quantite_totale)}</b>
                      </span>
                    ))}
                  </div>

                  <p className="mt-3 flex items-center gap-1.5 border-t border-dashed border-[#e9d5b8] pt-3 text-xs font-semibold text-[#b4541f]">
                    <Truck size={13} /> Livraison séparée
                  </p>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Carte en dernier, avec chiffres clés flottants */}
      {data && !erreur && (
        <div className="relative overflow-hidden rounded-[2rem] shadow-xl shadow-[#75452f]/15 ring-1 ring-black/5">
          <CarteRegroupement groupes={data.groupes} rayonKm={rayon} />
          <div className="pointer-events-none absolute bottom-4 left-4 z-[500] flex flex-wrap gap-2">
            <Stat valeur={groupes.length} label="groupes" />
            <Stat valeur={data.nombre_commerces} label="commerces" />
            <Stat valeur={isoles.length} label="isolés" />
          </div>
        </div>
      )}
    </div>
  );
}
