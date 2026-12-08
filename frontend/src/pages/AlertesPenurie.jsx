
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  Gauge,
  Plus,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import { api } from "../api";
import { NIVEAUX, fmtNombre } from "../niveaux";
import { telechargerCsv } from "../exportCsv";

const normaliserListe = (data, cles = []) => {
  if (Array.isArray(data)) return data;
  for (const cle of cles) {
    if (Array.isArray(data?.[cle])) return data[cle];
  }
  return [];
};

const debutTexte = (value) => String(value ?? "").trim().toLowerCase();

const creerLienNouveauLot = (lot, centreId) => {
  const params = new URLSearchParams();

  if (centreId) params.set("centre", centreId);
  if (lot?.id_lot) params.set("id_lot", lot.id_lot);
  if (lot?.type_ressource) params.set("type_ressource", lot.type_ressource);
  if (lot?.quantite != null) {
    params.set("quantite_totale_lot", String(lot.quantite));
  }

  return `/ressources/nouveau?${params.toString()}`;
};

const niveauLabel = (niveau) => {
  const valeur = String(niveau ?? "").toUpperCase();
  return (NIVEAUX?.[valeur]?.label ?? valeur) || "Non défini";
};

const niveauStyle = (niveau) => {
  const valeur = String(niveau ?? "").toUpperCase();
  const styles = {
    FAIBLE: "bg-amber-50 text-amber-800 border-amber-200",
    MOYENNE: "bg-orange-50 text-orange-800 border-orange-200",
    ELEVEE: "bg-red-50 text-red-800 border-red-200",
    CRITIQUE: "bg-red-100 text-red-900 border-red-300",
  };
  return styles[valeur] ?? "bg-stone-100 text-stone-700 border-stone-200";
};

function BarreNiveau({ valeur }) {
  const pourcentage = Math.max(0, Math.min(100, Number(valeur) || 0));

  return (
    <div
      className="h-2.5 w-full overflow-hidden rounded-full bg-stone-100"
      role="progressbar"
      aria-label="Stock utilisable par rapport au seuil"
      aria-valuenow={Math.round(pourcentage)}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className="h-full rounded-full bg-gradient-to-r from-orange-500 to-orange-700 transition-all duration-500"
        style={{ width: `${pourcentage}%` }}
      />
    </div>
  );
}

export default function AlertesPenurie() {
  const [alertes, setAlertes] = useState([]);
  const [typesSansSeuil, setTypesSansSeuil] = useState([]);
  const [lots, setLots] = useState([]);
  const [centres, setCentres] = useState([]);
  const [filtreNiveau, setFiltreNiveau] = useState("TOUS");
  const [chargement, setChargement] = useState(true);
  const [actualisation, setActualisation] = useState(false);
  const [erreur, setErreur] = useState("");

  const charger = useCallback(async (silencieux = false) => {
    if (silencieux) setActualisation(true);
    else setChargement(true);

    setErreur("");

    try {
      const [alertesData, lotsData, centresData] = await Promise.all([
        api.get("/ressources/alertes/"),
        api.get("/ressources/lots/"),
        api.get("/ressources/centres/"),
      ]);

      setAlertes(normaliserListe(alertesData, ["alertes", "results"]));
      setTypesSansSeuil(
        Array.isArray(alertesData)
          ? []
          : normaliserListe(alertesData, ["types_sans_seuil", "sans_seuil"])
      );
      setLots(normaliserListe(lotsData, ["results"]));
      setCentres(normaliserListe(centresData, ["results"]));
    } catch (e) {
      setErreur(
        e?.detail || e?.message || "Impossible de charger les alertes de pénurie."
      );
    } finally {
      setChargement(false);
      setActualisation(false);
    }
  }, []);

  useEffect(() => {
    charger();
    const intervalle = setInterval(() => charger(true), 10000);
    return () => clearInterval(intervalle);
  }, [charger]);

  const alertesFiltrees = useMemo(() => {
    if (filtreNiveau === "TOUS") return alertes;
    return alertes.filter(
      (alerte) => String(alerte.niveau ?? "").toUpperCase() === filtreNiveau
    );
  }, [alertes, filtreNiveau]);

  const compteurs = useMemo(() => {
    const resultat = { CRITIQUE: 0, ELEVEE: 0, MOYENNE: 0, FAIBLE: 0 };

    alertes.forEach((alerte) => {
      const niveau = String(alerte.niveau ?? "").toUpperCase();
      if (Object.hasOwn(resultat, niveau)) resultat[niveau] += 1;
    });

    return resultat;
  }, [alertes]);

  const trouverCentre = (nom) =>
    centres.find((centre) => debutTexte(centre.nom) === debutTexte(nom));

  const trouverLot = (lotAlerte) => {
    const idLot = debutTexte(lotAlerte?.id_lot);
    const centreNom = debutTexte(lotAlerte?.centre_nom);

    return lots.find((lot) => {
      if (debutTexte(lot.id_lot) !== idLot) return false;
      if (!centreNom) return true;
      return debutTexte(lot.centre_nom) === centreNom;
    });
  };

  const lienLot = (lotAlerte, typeRessource) => {
    const lotExistant = trouverLot(lotAlerte);

    if (lotExistant?.id) {
      return `/ressources/${lotExistant.id}/modifier`;
    }

    const centre = trouverCentre(lotAlerte?.centre_nom);
    return creerLienNouveauLot(
      { ...lotAlerte, type_ressource: typeRessource },
      centre?.id
    );
  };

  const exporter = () => {
    const lignes = alertesFiltrees.map((alerte) => ({
      Ressource: alerte.type_ressource ?? "",
      Niveau: niveauLabel(alerte.niveau),
      Nature: alerte.nature ?? "",
      "Stock enregistré": alerte.stock_enregistre ?? "",
      "Stock utilisable": alerte.stock_utilisable ?? "",
      "Stock projeté": alerte.stock_projete ?? "",
      Seuil: alerte.seuil ?? "",
      Message: alerte.message ?? "",
    }));

    telechargerCsv(lignes, "alertes-penurie.csv");
  };

  if (chargement) {
    return (
      <div className="flex min-h-64 items-center justify-center gap-3 text-stone-500">
        <RefreshCw className="h-5 w-5 animate-spin text-orange-700" />
        Chargement des alertes...
      </div>
    );
  }

  return (
    <main className="space-y-6">
      <header className="flex flex-col justify-between gap-4 md:flex-row md:items-end">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-orange-700">
            Surveillance des stocks
          </p>
          <h1 className="mt-2 font-[Fraunces] text-3xl font-semibold tracking-tight text-stone-900">
            Alertes de pénurie
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-stone-500">
            Suivi des ressources sous leur seuil, en tenant compte des lots
            utilisables et des péremptions proches.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={exporter}
            disabled={!alertesFiltrees.length}
            className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm font-semibold text-stone-700 shadow-sm transition hover:border-orange-300 hover:bg-orange-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download size={16} />
            Exporter ({alertesFiltrees.length})
          </button>
          <button
            onClick={() => charger(true)}
            disabled={actualisation}
            className="btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:brightness-95 disabled:opacity-60"
          >
            <RefreshCw size={16} className={actualisation ? "animate-spin" : ""} />
            Actualiser
          </button>
        </div>
      </header>

      {erreur && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {erreur}
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          ["CRITIQUE", "Critiques", "from-red-500 to-red-700", "border-red-200"],
          ["ELEVEE", "Élevées", "from-orange-500 to-orange-700", "border-orange-200"],
          ["MOYENNE", "Moyennes", "from-amber-400 to-amber-600", "border-amber-200"],
          ["FAIBLE", "Faibles", "from-stone-400 to-stone-600", "border-stone-200"],
        ].map(([niveau, label, gradient, bordure]) => (
          <button
            key={niveau}
            onClick={() =>
              setFiltreNiveau(filtreNiveau === niveau ? "TOUS" : niveau)
            }
            aria-pressed={filtreNiveau === niveau}
            className={`group relative overflow-hidden rounded-2xl border bg-white p-5 text-left shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-md ${bordure} ${
              filtreNiveau === niveau ? "ring-2 ring-orange-400 ring-offset-2" : ""
            }`}
          >
            <div className={`absolute inset-x-0 top-0 h-1 bg-gradient-to-r ${gradient}`} />
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-stone-500">{label}</span>
              <ShieldAlert className="h-5 w-5 text-stone-400 transition group-hover:text-orange-700" />
            </div>
            <p className="mt-3 text-3xl font-semibold tabular-nums tracking-tight text-stone-900">
              {compteurs[niveau]}
            </p>
            <p className="mt-1 text-xs text-stone-400">
              {filtreNiveau === niveau ? "Filtre actif · Cliquer pour retirer" : "Cliquer pour filtrer"}
            </p>
          </button>
        ))}
      </section>

      <section className="flex flex-col justify-between gap-3 rounded-2xl border border-stone-200 bg-white p-4 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h2 className="font-semibold text-stone-900">Alertes détectées</h2>
          <p className="mt-1 text-sm text-stone-500">
            {alertesFiltrees.length} résultat(s)
            {filtreNiveau !== "TOUS" ? ` · Niveau ${niveauLabel(filtreNiveau)}` : ""}
          </p>
        </div>

        <select
          value={filtreNiveau}
          onChange={(e) => setFiltreNiveau(e.target.value)}
          className="w-full rounded-xl border border-stone-200 bg-stone-50 px-3 py-2.5 text-sm text-stone-800 outline-none transition focus:border-orange-500 focus:ring-2 focus:ring-orange-100 sm:w-56"
          aria-label="Filtrer les alertes par niveau"
        >
          <option value="TOUS">Tous les niveaux</option>
          <option value="CRITIQUE">Critique</option>
          <option value="ELEVEE">Élevée</option>
          <option value="MOYENNE">Moyenne</option>
          <option value="FAIBLE">Faible</option>
        </select>
      </section>

      {alertesFiltrees.length === 0 ? (
        <section className="rounded-2xl border border-emerald-200 bg-emerald-50 p-8 text-center">
          <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-700" />
          <h2 className="mt-3 text-lg font-semibold text-emerald-900">
            Aucune alerte pour ce filtre
          </h2>
          <p className="mt-1 text-sm text-emerald-800">
            Les ressources correspondant à ce niveau ne présentent pas d'alerte détectée.
          </p>
          {filtreNiveau !== "TOUS" && (
            <button
              onClick={() => setFiltreNiveau("TOUS")}
              className="mt-4 text-sm font-semibold text-emerald-900 underline underline-offset-4"
            >
              Afficher tous les niveaux
            </button>
          )}
        </section>
      ) : (
        <section className="space-y-4">
          {alertesFiltrees.map((alerte, index) => {
            const stock = Number(alerte.stock_utilisable ?? 0);
            const seuil = Number(alerte.seuil ?? 0);

            const ratio = seuil > 0
              ? Math.max(0, Math.min(100, (stock / seuil) * 100))
              : 0;
            const lotsARisque = Array.isArray(alerte.lots_a_risque)
              ? alerte.lots_a_risque
              : [];

            return (
              <article
                key={`${alerte.type_ressource}-${index}`}
                className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm transition hover:shadow-md"
              >
                <div className="flex flex-col justify-between gap-3 border-b border-stone-100 bg-gradient-to-r from-orange-50/70 to-white p-5 sm:flex-row sm:items-start">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-lg font-semibold text-stone-900">
                        {alerte.type_ressource || "Ressource non précisée"}
                      </h3>
                      <span className={`rounded-full border px-3 py-1 text-xs font-bold ${niveauStyle(alerte.niveau)}`}>
                        {niveauLabel(alerte.niveau)}
                      </span>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-stone-600">
                      {alerte.message || "Une situation de pénurie a été détectée."}
                    </p>
                    {alerte.nature && (
                      <p className="mt-2 text-xs font-semibold uppercase tracking-wider text-stone-400">
                        {String(alerte.nature).replaceAll("_", " ")}
                      </p>
                    )}
                  </div>

                  <div className="flex shrink-0 items-center gap-2 self-start rounded-xl border border-orange-200 bg-white px-3 py-2 text-sm font-semibold text-orange-800 shadow-sm">
                    <AlertTriangle size={16} />
                    Seuil : {fmtNombre(seuil)}
                  </div>
                </div>

                <div className="grid gap-5 p-5 md:grid-cols-3">
                  <div className="rounded-xl bg-stone-50 p-4">
                    <p className="text-xs font-bold uppercase tracking-wider text-stone-400">Stock utilisable</p>
                    <p className="mt-2 text-2xl font-semibold tabular-nums text-stone-900">{fmtNombre(stock)}</p>
                    <div className="mt-3">
                      <BarreNiveau valeur={ratio} />
                    </div>
                    <p className="mt-2 text-xs font-medium text-stone-500">
                      {seuil > 0 ? `${ratio.toFixed(0)} % du seuil` : "Aucun seuil défini"}
                    </p>
                  </div>

                  <div className="rounded-xl bg-stone-50 p-4">
                    <p className="text-xs font-bold uppercase tracking-wider text-stone-400">Stock enregistré</p>
                    <p className="mt-2 text-2xl font-semibold tabular-nums text-stone-900">
                      {fmtNombre(alerte.stock_enregistre ?? 0)}
                    </p>
                    <p className="mt-2 text-xs text-stone-500">Quantité totale enregistrée dans les lots</p>
                  </div>

                  <div className="rounded-xl bg-stone-50 p-4">
                    <p className="text-xs font-bold uppercase tracking-wider text-stone-400">Stock projeté</p>
                    <p className="mt-2 text-2xl font-semibold tabular-nums text-stone-900">
                      {fmtNombre(alerte.stock_projete ?? stock)}
                    </p>
                    <p className="mt-2 text-xs text-stone-500">Projection tenant compte des lots à risque</p>
                  </div>
                </div>

                {Array.isArray(alerte.quantites_par_centre) && alerte.quantites_par_centre.length > 0 && (
                  <div className="border-t border-stone-100 px-5 py-4">
                    <h4 className="mb-3 text-sm font-semibold text-stone-800">Répartition par centre</h4>
                    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                      {alerte.quantites_par_centre.map((centre, i) => (
                        <div key={`${centre.centre_nom}-${i}`} className="flex items-center justify-between gap-3 rounded-xl border border-stone-100 bg-stone-50 px-3 py-3 text-sm transition hover:border-orange-200 hover:bg-orange-50/50">
                          <span className="text-stone-600">{centre.centre_nom || "Centre"}</span>
                          <strong className="tabular-nums text-stone-900">{fmtNombre(centre.quantite ?? 0)}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="border-t border-stone-100 px-5 py-4">
                  <div className="mb-3 flex items-center gap-2">
                    <Clock size={16} className="text-orange-700" />
                    <h4 className="text-sm font-semibold text-stone-800">Lots à risque</h4>
                    <span className="ml-auto rounded-full bg-stone-100 px-2.5 py-1 text-xs font-semibold text-stone-500">
                      {lotsARisque.length}
                    </span>
                  </div>

                  {lotsARisque.length === 0 ? (
                    <p className="text-sm text-stone-500">Aucun lot à risque détaillé pour cette alerte.</p>
                  ) : (
                    <div className="space-y-2">
                      {lotsARisque.map((lot, i) => (
                        <div key={`${lot.id_lot}-${lot.centre_nom}-${i}`} className="flex flex-col justify-between gap-3 rounded-xl border border-stone-100 p-3 transition hover:border-orange-200 hover:bg-orange-50/40 sm:flex-row sm:items-center">
                          <div>
                            <p className="font-semibold text-stone-800">{lot.id_lot || "Lot sans référence"}</p>
                            <p className="mt-1 text-xs text-stone-500">
                              {lot.centre_nom || "Centre non précisé"} · {fmtNombre(lot.quantite ?? 0)}
                            </p>
                          </div>
                          <div className="flex items-center justify-between gap-3">
                            <span className="rounded-full bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-800">
                              {Number(lot.jours_restants) <= 0 ? "Périmé" : `${lot.jours_restants} jour(s) restant(s)`}
                            </span>
                            <Link
                              to={lienLot(lot, alerte.type_ressource)}
                              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold text-orange-800 transition hover:bg-orange-100"
                            >
                              Voir le lot <ExternalLink size={14} />
                            </Link>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </article>
            );
          })}
        </section>
      )}

      {typesSansSeuil.length > 0 && (
        <section className="rounded-2xl border border-amber-200 bg-amber-50/70 p-5">
          <div className="flex items-start gap-3">
            <Gauge className="mt-0.5 h-5 w-5 shrink-0 text-amber-800" />
            <div className="min-w-0 flex-1">
              <h2 className="font-semibold text-amber-950">Ressources sans seuil configuré</h2>
              <p className="mt-1 text-sm text-amber-900">
                Ces ressources ne peuvent pas être comparées à un seuil de stock tant qu'aucun seuil n'est défini.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {typesSansSeuil.map((type, index) => {
                  const nom = typeof type === "string"
                    ? type
                    : type.type_ressource ?? type.nom ?? "Ressource";
                  return (
                    <span key={`${nom}-${index}`} className="rounded-full border border-amber-200 bg-white px-3 py-1.5 text-xs font-medium text-amber-900">
                      {nom}
                    </span>
                  );
                })}
              </div>
              <Link to="/ressources/seuils" className="mt-4 inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-semibold text-amber-950 transition hover:bg-amber-100">
                <Plus size={15} /> Configurer les seuils
              </Link>
            </div>
          </div>
        </section>
      )}

      <section className="rounded-2xl border border-stone-200 bg-stone-50 p-5">
        <h2 className="font-semibold text-stone-900">Comment les alertes sont calculées</h2>
        <div className="mt-4 grid gap-4 text-sm text-stone-600 md:grid-cols-3">
          <div className="rounded-xl bg-white p-4">
            <p className="font-semibold text-stone-800">1. Stock utilisable</p>
            <p className="mt-1 leading-6">Les quantités des lots conformes et non périmés sont prises en compte.</p>
          </div>
          <div className="rounded-xl bg-white p-4">
            <p className="font-semibold text-stone-800">2. Stock projeté</p>
            <p className="mt-1 leading-6">Les lots arrivant à péremption dans l'horizon de projection sont pris en compte dans l'estimation.</p>
          </div>
          <div className="rounded-xl bg-white p-4">
            <p className="font-semibold text-stone-800">3. Niveau d'alerte</p>
            <p className="mt-1 leading-6">Le niveau est déterminé par les règles de calcul du module et le rapport entre le stock et le seuil configuré.</p>
          </div>
        </div>
        <p className="mt-4 border-t border-stone-200 pt-3 text-xs text-stone-500">
          Les niveaux sont des indicateurs internes calculés par l'application, et non une classification réglementaire.
        </p>
      </section>
    </main>
  );
}
