import { useCallback, useEffect, useState } from "react";
import {
  MapPin, Store, Truck, Flame, ChevronRight, Unlink, Crosshair, LocateFixed, Loader2, Check,
} from "lucide-react";
import { api } from "../api.js";
import CarteRegroupement from "../components/CarteRegroupement.jsx";
import { couleurGroupe } from "../components/couleursGroupes.js";
import ChoisirPosition from "../components/ChoisirPosition.jsx";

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

/* Plus proche voisin depuis un point de départ donné */
function plusProcheVoisin(commerces, depart) {
  const restants = commerces.filter((_, i) => i !== depart);
  const ordre = [commerces[depart]];
  let total = 0;
  while (restants.length) {
    const dernier = ordre[ordre.length - 1];
    let meilleur = 0;
    let dMin = Infinity;
    restants.forEach((c, i) => {
      const d = distanceKm(dernier, c);
      if (d < dMin) { dMin = d; meilleur = i; }
    });
    total += dMin;
    ordre.push(restants.splice(meilleur, 1)[0]);
  }
  return { ordre, total };
}

/* Essaie chaque commerce comme point de départ et garde le trajet le plus court */
function calculerTournee(commerces) {
  if (commerces.length === 0) return { ordre: [], total: 0 };
  let meilleure = null;
  commerces.forEach((_, i) => {
    const t = plusProcheVoisin(commerces, i);
    if (!meilleure || t.total < meilleure.total) meilleure = t;
  });
  return meilleure;
}

/* Retarde une valeur (évite un appel API à chaque cran du curseur) */
function useDiffere(valeur, delai = 300) {
  const [v, setV] = useState(valeur);
  useEffect(() => {
    const t = setTimeout(() => setV(valeur), delai);
    return () => clearTimeout(t);
  }, [valeur, delai]);
  return v;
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
  if (!produits?.length) {
    return <p className={`text-sm ${clair ? "text-white/60" : "text-slate-400"}`}>Aucun produit.</p>;
  }
  const max = Math.max(...produits.map((p) => Number(p.quantite_totale)), 1);
  return (
    <ul className="space-y-3">
      {produits.map((p) => (
        <li key={p.produit_id}>
          <div className="flex items-baseline justify-between gap-3 text-sm">
            <span className={clair ? "text-white/90" : "font-medium text-slate-700"}>
              {p.produit_nom}
              <span className={`ml-1.5 text-[11px] ${clair ? "text-white/50" : "text-slate-400"}`}>
                · {p.nombre_demandes} demande(s)
              </span>
            </span>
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

function BoutonCarte({ onClick, clair }) {
  return (
    <button type="button" onClick={onClick}
      className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-bold transition ${
        clair ? "bg-white/15 text-white hover:bg-white/25" : "bg-[#f6ecdd] text-[#75452f] hover:bg-[#e9d5b8]"
      }`}>
      <Crosshair size={13} /> Voir sur la carte
    </button>
  );
}

/* ---------- Localisation des commerces ---------- */

function LocaliserCommerces({ sansPosition, onEnregistre }) {
  const [commerces, setCommerces] = useState([]);
  const [choix, setChoix] = useState("");
  // position cliquée sur la carte, pour le commerce indiqué par "id"
  const [saisie, setSaisie] = useState(null);
  const [envoi, setEnvoi] = useState(false);
  const [message, setMessage] = useState(null);

  const charger = useCallback(() => {
    api.get("/commerces/")
      .then((d) => setCommerces(Array.isArray(d) ? d : d?.results || []))
      .catch(() => setMessage({ ok: false, texte: "Impossible de charger les commerces." }));
  }, []);

  useEffect(charger, [charger]);

  // Les commerces à localiser en premier dans la liste
  const aLocaliser = new Set(sansPosition.map((c) => c.id));
  const tries = [...commerces].sort(
    (a, b) => aLocaliser.has(b.id) - aLocaliser.has(a.id) || a.nom_boutique.localeCompare(b.nom_boutique),
  );

  const choixEffectif = choix || (tries.length ? String(tries[0].id) : "");
  const commerce = commerces.find((c) => String(c.id) === choixEffectif);

  const position = saisie && commerce && saisie.id === commerce.id
    ? saisie
    : {
      latitude: commerce?.latitude != null ? Number(commerce.latitude) : null,
      longitude: commerce?.longitude != null ? Number(commerce.longitude) : null,
    };

  const changerCommerce = (id) => {
    setChoix(id);
    setSaisie(null);
    setMessage(null);
  };

  const enregistrer = () => {
    setEnvoi(true);
    setMessage(null);
    api.patch(`/commerces/${commerce.id}/position/`,
      { latitude: position.latitude, longitude: position.longitude })
      .then(() => {
        setMessage({ ok: true, texte: `Position de « ${commerce.nom_boutique} » enregistrée.` });
        setSaisie(null);
        charger();
        onEnregistre();
      })
      .catch((e) => {
        const detail = e.latitude?.[0] || e.longitude?.[0] || e.detail || "Enregistrement impossible.";
        setMessage({ ok: false, texte: detail });
      })
      .finally(() => setEnvoi(false));
  };

  const positionChoisie = position.latitude != null && position.longitude != null;

  return (
    <section className="rounded-[2rem] bg-white p-5 shadow-sm ring-1 ring-black/5 sm:p-6">
      <div className="flex flex-wrap items-start gap-3">
        <span className="grid h-11 w-11 place-items-center rounded-2xl bg-[#f6ecdd] text-[#75452f]">
          <LocateFixed size={20} />
        </span>
        <div className="flex-1">
          <h2 className="text-lg font-bold text-[#3b2417]">Position des commerces</h2>
          <p className="text-sm text-slate-500">
            Un commerce sans position GPS ne peut pas être regroupé. Choisissez-le puis cliquez sur la carte.
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-5">
        <div className="space-y-3 lg:col-span-2">
          <label htmlFor="commerce" className="block text-xs font-semibold text-slate-600">
            Commerce
            <select id="commerce" value={choixEffectif} onChange={(e) => changerCommerce(e.target.value)}
              className="mt-1 block w-full rounded-xl border border-black/5 bg-white px-3 py-2 text-sm outline-none focus:ring-4 focus:ring-amber-100">
              {tries.map((c) => (
                <option key={c.id} value={c.id}>
                  {aLocaliser.has(c.id) ? "⚠ " : c.latitude == null ? "○ " : "✓ "}
                  {c.nom_boutique} — {c.zone_nom}
                </option>
              ))}
            </select>
          </label>
          {commerce && (
            <p className="flex items-center gap-1.5 text-xs text-slate-500">
              <MapPin size={12} /> {commerce.adresse || "Adresse non renseignée"}
            </p>
          )}
          {commerce && aLocaliser.has(commerce.id) && (
            <p className="rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
              Ce commerce a des demandes en attente qui n'apparaissent pas dans le regroupement.
            </p>
          )}
          <button type="button" disabled={!positionChoisie || envoi} onClick={enregistrer}
            className="inline-flex items-center gap-2 rounded-xl bg-[#75452f] px-4 py-2.5 text-sm font-bold text-white transition hover:bg-[#603822] disabled:opacity-50">
            {envoi ? <Loader2 size={16} className="animate-spin" /> : <Check size={16} />}
            Enregistrer la position
          </button>
          {message && (
            <p className={`rounded-xl p-3 text-sm ${message.ok ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-600"}`}>
              {message.texte}
            </p>
          )}
        </div>
        <div className="lg:col-span-3">
          {commerce && (
            <ChoisirPosition
              key={commerce.id}
              latitude={position.latitude}
              longitude={position.longitude}
              onChange={(latitude, longitude) => setSaisie({ id: commerce.id, latitude, longitude })}
            />
          )}
        </div>
      </div>
    </section>
  );
}

/* ---------- Page ---------- */

export default function Regroupement() {
  const [rayon, setRayon] = useState(2);
  const [minimum, setMinimum] = useState(2);
  // dernier résultat reçu, avec la requête qui l'a produit
  const [resultat, setResultat] = useState({ cle: null, data: null, erreur: "" });
  const [tourneeVisible, setTourneeVisible] = useState(false);
  const [focusId, setFocusId] = useState(null);
  const [version, setVersion] = useState(0);

  const rayonDiffere = useDiffere(rayon);

  const cle = `${rayonDiffere}|${minimum}|${version}`;

  useEffect(() => {
    let annule = false; // ignore une réponse arrivée après un réglage plus récent
    api.get(`/regroupement/?rayon_km=${rayonDiffere}&min_commerces=${minimum}`)
      .then((d) => { if (!annule) setResultat({ cle, data: d, erreur: "" }); })
      .catch((e) => {
        if (!annule) {
          setResultat((r) => ({ ...r, cle, erreur: e.erreur || e.detail || "Impossible de calculer le regroupement." }));
        }
      });
    return () => { annule = true; };
  }, [cle, rayonDiffere, minimum]);

  const { data, erreur } = resultat;
  const chargement = resultat.cle !== cle || rayon !== rayonDiffere;

  // Le backend renvoie déjà les groupes classés par priorité puis les isolés.
  const tous = data?.groupes || [];
  const groupes = tous.filter((g) => !g.isole);
  const isoles = tous.filter((g) => g.isole);
  const [premier, ...autres] = groupes;

  const trajet = premier ? calculerTournee(premier.commerces) : null;

  // Un groupe zoomé qui disparaît après un changement de réglage n'est plus suivi
  const focusEffectif = tous.some((g) => g.id === focusId) ? focusId : null;

  const voirSurCarte = (id) => {
    setFocusId(id);
    document.getElementById("carte")?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const champ =
    "rounded-xl border border-black/5 bg-white px-3 py-2 text-sm outline-none focus:ring-4 focus:ring-amber-100";

  return (
    <div className="space-y-6">
      {/* En-tête + réglages */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-extrabold text-[#3b2417]">Regroupement par zone</h1>
          <p className="mt-1 max-w-xl text-sm text-slate-500">
            Les commerces voisins ayant des demandes en attente sont réunis pour organiser une seule tournée de livraison.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-5 rounded-2xl bg-white/70 px-5 py-3 backdrop-blur">
          <label htmlFor="rayon" className="text-xs font-semibold text-slate-600">
            Distance entre voisins : <span className="text-[#75452f]">{rayon} km</span>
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
          {chargement && <Loader2 size={18} className="animate-spin text-[#75452f]" aria-label="Calcul en cours" />}
        </div>
      </div>

      {erreur && <p className="rounded-2xl bg-rose-50 p-3 text-sm text-rose-600">{erreur}</p>}
      {data?.message && <p className="rounded-2xl bg-amber-100 p-3 text-sm text-amber-800">{data.message}</p>}
      {data?.commerces_sans_position?.length > 0 && !data.message && (
        <p className="rounded-2xl bg-amber-50 p-3 text-sm text-amber-800">
          {data.commerces_sans_position.length} commerce(s) avec des demandes en attente n'ont pas de position GPS
          et ne sont pas sur la carte : {data.commerces_sans_position.map((c) => c.nom).join(", ")}.
          Localisez-les en bas de la page.
        </p>
      )}

      {/* Carte avec chiffres clés flottants */}
      {data && !data.message && (
        <div id="carte" className="relative overflow-hidden rounded-[2rem] shadow-xl shadow-[#75452f]/15 ring-1 ring-black/5">
          <CarteRegroupement groupes={tous} focusId={focusEffectif}
            tournee={tourneeVisible ? trajet : null} />
          <div className="pointer-events-none absolute bottom-4 left-4 z-[500] flex flex-wrap gap-2">
            <Stat valeur={groupes.length} label="groupes" />
            <Stat valeur={data.nombre_commerces} label="commerces" />
            <Stat valeur={isoles.length} label="isolés" />
            <Stat valeur={data.nombre_demandes} label="demandes" />
          </div>
          {focusEffectif && (
            <button type="button" onClick={() => setFocusId(null)}
              className="absolute right-4 top-4 z-[500] rounded-xl bg-white px-3 py-2 text-xs font-bold text-[#3b2417] shadow-lg">
              Voir tous les groupes
            </button>
          )}
        </div>
      )}

      {data && !data.message && tous.length > 0 && groupes.length === 0 && (
        <p className="rounded-3xl bg-white p-8 text-center text-slate-400">
          Aucun groupe avec ces réglages. Augmentez la distance ou baissez le minimum de commerces.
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
              <h2 className="mt-4 flex items-center gap-3 text-2xl font-extrabold">
                <span className="h-3.5 w-3.5 rounded-full ring-2 ring-white" style={{ background: couleurGroupe(premier) }} />
                Groupe {premier.numero}
              </h2>
              <p className="mt-1 text-sm text-white/70">
                {premier.nombre_demandes} demande(s) dans {premier.nombre_commerces} commerces voisins
                {premier.etendue_km > 0 && <> (rayon {fmt(premier.etendue_km.toFixed(1))} km)</>} : une tournée suffit.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {premier.commerces.map((c) => (
                  <span key={c.id} className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs font-semibold">
                    <Store size={12} /> {c.nom}
                  </span>
                ))}
              </div>

              <div className="mt-6 flex flex-wrap gap-2">
                <button type="button"
                  onClick={() => {
                    setTourneeVisible((t) => !t);
                    if (!tourneeVisible) voirSurCarte(premier.id);
                  }}
                  className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-bold text-[#4a2b1b] transition hover:bg-amber-50">
                  <Truck size={16} /> {tourneeVisible ? "Masquer la tournée" : "Planifier la tournée"}
                </button>
                <BoutonCarte clair onClick={() => voirSurCarte(premier.id)} />
              </div>

              {tourneeVisible && trajet && (
                <div className="mt-4 rounded-2xl bg-black/15 p-4 text-sm">
                  <p className="mb-3 text-xs font-semibold text-white/60">
                    Ordre de passage · distance à vol d'oiseau : {trajet.total.toFixed(1)} km
                  </p>
                  <ol className="space-y-2">
                    {trajet.ordre.map((c, i) => (
                      <li key={c.id} className="flex items-center gap-3">
                        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-amber-300 text-xs font-bold text-[#4a2b1b]">
                          {i + 1}
                        </span>
                        <span className="flex-1">{c.nom}</span>
                        {i > 0 && (
                          <span className="text-xs text-white/50">
                            +{distanceKm(trajet.ordre[i - 1], c).toFixed(1)} km
                          </span>
                        )}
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
            {autres.map((g) => (
              <details key={g.id} className="group rounded-2xl bg-white shadow-sm ring-1 ring-black/5 open:shadow-lg">
                <summary className="flex cursor-pointer list-none items-center gap-4 p-4">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-sm font-extrabold text-white"
                    style={{ background: couleurGroupe(g) }}>
                    {g.numero}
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
                  <div className="mt-4"><BoutonCarte onClick={() => voirSurCarte(g.id)} /></div>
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
              <p className="text-sm text-[#8a6a52]">Pas assez de voisins à cette distance : livraison séparée.</p>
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

                  <div className="mt-3 flex items-center justify-between border-t border-dashed border-[#e9d5b8] pt-3">
                    <p className="flex items-center gap-1.5 text-xs font-semibold text-[#b4541f]">
                      <Truck size={13} /> Livraison séparée
                    </p>
                    <button type="button" onClick={() => voirSurCarte(g.id)}
                      className="text-xs font-bold text-[#75452f] hover:underline">
                      Carte
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      <LocaliserCommerces
        sansPosition={data?.commerces_sans_position || []}
        onEnregistre={() => setVersion((v) => v + 1)}
      />
    </div>
  );
}
