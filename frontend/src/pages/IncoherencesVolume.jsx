
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  Info,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { api } from "../api";
import { fmtNombre } from "../niveaux";
import { telechargerCsv } from "../exportCsv";

const normaliserListe = (data, cles = []) => {
  if (Array.isArray(data)) return data;

  for (const cle of cles) {
    if (Array.isArray(data?.[cle])) return data[cle];
  }

  return [];
};

const normaliserTexte = (value) =>
  String(value ?? "").trim().toLowerCase();

const titreRegle = (regle) => {
  const titres = {
    CAPACITE_DEPASSEE: "Capacité dépassée",
    VOLUME_ABERRANT: "Volume aberrant",
    DOUBLON: "Doublon potentiel",
    PART_NON_UTILISABLE: "Part non utilisable élevée",
    LOT_NON_CONFORME: "Lot non conforme",
    CAPACITE: "Capacité dépassée",
    ABERRANT: "Volume aberrant",
    DUPLICATE: "Doublon potentiel",
  };

  const cle = String(regle ?? "").toUpperCase();

  return (
    titres[cle] ??
    String(regle ?? "Incohérence").replaceAll("_", " ").toLowerCase()
  );
};

const couleurRegle = (regle) => {
  const cle = String(regle ?? "").toUpperCase();

  if (cle.includes("CAPACITE") || cle.includes("ABERRANT")) {
    return "border-red-200 bg-red-50 text-red-800";
  }

  if (cle.includes("DOUBLON") || cle.includes("DUPLICATE")) {
    return "border-amber-200 bg-amber-50 text-amber-800";
  }

  return "border-orange-200 bg-orange-50 text-orange-800";
};

const creerLienNouveauLot = (idLot, centreId, typeRessource) => {
  const params = new URLSearchParams();

  if (centreId) params.set("centre", centreId);
  if (idLot) params.set("id_lot", idLot);
  if (typeRessource) params.set("type_ressource", typeRessource);

  return `/ressources/nouveau?${params.toString()}`;
};

export default function IncoherencesVolume() {
  const [incoherences, setIncoherences] = useState([]);
  const [lots, setLots] = useState([]);
  const [centres, setCentres] = useState([]);

  const [filtre, setFiltre] = useState("TOUS");
  const [recherche, setRecherche] = useState("");

  const [chargement, setChargement] = useState(true);
  const [actualisation, setActualisation] = useState(false);
  const [erreur, setErreur] = useState("");

  const charger = useCallback(async (silencieux = false) => {
    if (silencieux) setActualisation(true);
    else setChargement(true);

    setErreur("");

    try {
      const [incoherencesData, lotsData, centresData] = await Promise.all([
        api.get("/ressources/incoherences/"),
        api.get("/ressources/lots/"),
        api.get("/ressources/centres/"),
      ]);

      setIncoherences(
        normaliserListe(incoherencesData, ["incoherences", "results"])
      );
      setLots(normaliserListe(lotsData, ["results"]));
      setCentres(normaliserListe(centresData, ["results"]));
    } catch (e) {
      setErreur(
        e?.detail ||
          e?.message ||
          "Impossible de charger les incohérences."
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

  const reglesDisponibles = useMemo(() => {
    return [
      ...new Set(
        incoherences
          .map((item) => item.regle ?? item.type ?? item.nature)
          .filter(Boolean)
      ),
    ];
  }, [incoherences]);

  const incoherencesFiltrees = useMemo(() => {
    const terme = normaliserTexte(recherche);

    return incoherences.filter((item) => {
      const regle = item.regle ?? item.type ?? item.nature ?? "";

      const correspondRegle =
        filtre === "TOUS" || String(regle).toUpperCase() === filtre;

      const texte = [
        item.message,
        item.type_ressource,
        item.centre_nom,
        item.regle,
        item.type,
        item.nature,
        ...(Array.isArray(item.lots) ? item.lots : []),
      ]
        .flat()
        .join(" ");

      return correspondRegle && normaliserTexte(texte).includes(terme);
    });
  }, [incoherences, filtre, recherche]);

  const trouverCentre = (nom) =>
    centres.find(
      (centre) => normaliserTexte(centre.nom) === normaliserTexte(nom)
    );

  const trouverLot = (idLot, centreNom) => {
    const reference = normaliserTexte(idLot);
    const nomCentre = normaliserTexte(centreNom);

    return lots.find((lot) => {
      if (normaliserTexte(lot.id_lot) !== reference) return false;

      if (!nomCentre) return true;

      return normaliserTexte(lot.centre_nom) === nomCentre;
    });
  };

  const lienVersLot = (idLot, incoherence) => {
    const centreNom =
      incoherence.centre_nom ??
      incoherence.centre ??
      "";

    const lot = trouverLot(idLot, centreNom);

    if (lot?.id) {
      return `/ressources/${lot.id}/modifier`;
    }

    const centre = trouverCentre(centreNom);

    return creerLienNouveauLot(
      idLot,
      centre?.id,
      incoherence.type_ressource
    );
  };

  const extraireReferences = (item) => {
    if (!Array.isArray(item.lots)) return [];

    return item.lots
      .map((lot) => {
        if (typeof lot === "string" || typeof lot === "number") {
          return { id_lot: String(lot) };
        }

        return {
          id_lot: lot.id_lot ?? lot.reference ?? lot.lot ?? "",
          centre_nom: lot.centre_nom ?? item.centre_nom,
          quantite: lot.quantite,
        };
      })
      .filter((lot) => lot.id_lot);
  };

  const exporter = () => {
    if (!incoherencesFiltrees.length) return;

    const lignes = incoherencesFiltrees.map((item) => ({
      Règle: titreRegle(item.regle ?? item.type ?? item.nature),
      Ressource: item.type_ressource ?? "",
      Centre: item.centre_nom ?? "",
      Message: item.message ?? "",
      Lots: extraireReferences(item)
        .map((lot) => lot.id_lot)
        .join(", "),
    }));

    telechargerCsv(lignes, "incoherences-ressources.csv");
  };

  const compteurs = useMemo(() => {
    const resultat = {};

    incoherences.forEach((item) => {
      const cle = String(
        item.regle ?? item.type ?? item.nature ?? "AUTRE"
      ).toUpperCase();

      resultat[cle] = (resultat[cle] ?? 0) + 1;
    });

    return resultat;
  }, [incoherences]);

  if (chargement) {
    return (
      <div className="flex min-h-64 items-center justify-center text-stone-500">
        <RefreshCw className="mr-2 h-5 w-5 animate-spin" />
        Analyse des données en cours...
      </div>
    );
  }

  return (
    <main className="space-y-6">
      <header className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <p className="text-sm font-semibold uppercase tracking-widest text-orange-700">
            Contrôle de cohérence
          </p>

          <h1 className="mt-1 font-[Fraunces] text-3xl font-semibold text-stone-900">
            Incohérences de volume
          </h1>

          <p className="mt-2 max-w-2xl text-sm text-stone-500">
            Détection des anomalies de capacité, des volumes inhabituels, des
            doublons potentiels et des quantités non utilisables.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={exporter}
            disabled={!incoherencesFiltrees.length}
            className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm font-semibold text-stone-700 shadow-sm transition hover:border-orange-200 hover:bg-orange-50 hover:text-orange-900 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download size={16} />
            Exporter
          </button>

          <button
            onClick={() => charger(true)}
            disabled={actualisation}
            className="btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-md disabled:opacity-60"
          >
            <RefreshCw
              size={16}
              className={actualisation ? "animate-spin" : ""}
            />
            Actualiser
          </button>
        </div>
      </header>

      {erreur && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertTriangle size={17} className="shrink-0" />
          <span>{erreur}</span>
          <button
            onClick={() => setErreur("")}
            aria-label="Fermer le message d'erreur"
            className="ml-auto rounded-lg p-1 transition hover:bg-red-100"
          >
            <X size={16} />
          </button>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <button
          onClick={() => setFiltre("TOUS")}
          className={`group rounded-2xl border bg-white p-5 text-left shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-md ${
            filtre === "TOUS"
              ? "border-orange-300 ring-2 ring-orange-100"
              : "border-stone-200 hover:border-orange-200"
          }`}
        >
          <div className="flex items-center justify-between">
            <p className="text-sm text-stone-500">
              Incohérences détectées
            </p>
            <div className="rounded-xl bg-orange-50 p-2 text-orange-800 transition group-hover:scale-110">
              <AlertTriangle size={19} />
            </div>
          </div>

          <p className="mt-3 text-3xl font-semibold tabular-nums text-stone-900">
            {incoherences.length}
          </p>
        </button>

        {reglesDisponibles.slice(0, 3).map((regle) => {
          const cle = String(regle).toUpperCase();
          const actif = filtre === cle;

          return (
            <button
              key={regle}
              onClick={() => setFiltre(actif ? "TOUS" : cle)}
              className={`group rounded-2xl border bg-white p-5 text-left shadow-sm transition duration-200 hover:-translate-y-1 hover:shadow-md ${
                actif
                  ? "border-orange-300 ring-2 ring-orange-100"
                  : "border-stone-200 hover:border-orange-200"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <p className="text-sm text-stone-500">
                  {titreRegle(regle)}
                </p>
                <span
                  className={`rounded-lg p-2 transition group-hover:scale-110 ${
                    couleurRegle(regle)
                  }`}
                >
                  <AlertTriangle size={18} />
                </span>
              </div>

              <p className="mt-3 text-3xl font-semibold tabular-nums text-stone-900">
                {compteurs[cle] ?? 0}
              </p>
            </button>
          );
        })}
      </section>

      <section className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm">
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <div className="relative flex-1">
            <Search
              size={17}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-stone-400"
            />

            <input
              type="search"
              value={recherche}
              onChange={(e) => setRecherche(e.target.value)}
              placeholder="Rechercher une ressource, un centre, un lot..."
              className="w-full rounded-xl border border-stone-200 bg-stone-50 py-2.5 pl-10 pr-10 text-sm outline-none transition focus:border-orange-500 focus:bg-white focus:ring-2 focus:ring-orange-100"
            />

            {recherche && (
              <button
                type="button"
                onClick={() => setRecherche("")}
                aria-label="Effacer la recherche"
                className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 transition hover:text-stone-800"
              >
                <X size={16} />
              </button>
            )}
          </div>

          <select
            value={filtre}
            onChange={(e) => setFiltre(e.target.value)}
            className="rounded-xl border border-stone-200 bg-stone-50 px-3 py-2.5 text-sm text-stone-800 outline-none transition focus:border-orange-500 focus:bg-white focus:ring-2 focus:ring-orange-100"
            aria-label="Filtrer par type d'incohérence"
          >
            <option value="TOUS">Toutes les règles</option>

            {reglesDisponibles.map((regle) => (
              <option key={regle} value={String(regle).toUpperCase()}>
                {titreRegle(regle)}
              </option>
            ))}
          </select>
        </div>

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 pt-3">
          <p className="text-xs text-stone-500">
            {incoherencesFiltrees.length} résultat(s) sur {incoherences.length}
          </p>

          {(filtre !== "TOUS" || recherche) && (
            <button
              onClick={() => {
                setFiltre("TOUS");
                setRecherche("");
              }}
              className="text-xs font-semibold text-orange-800 transition hover:text-orange-950"
            >
              Réinitialiser les filtres
            </button>
          )}
        </div>
      </section>

      {incoherencesFiltrees.length === 0 ? (
        <section className="rounded-2xl border border-emerald-200 bg-gradient-to-br from-emerald-50 to-white p-10 text-center shadow-sm">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-100 text-emerald-700">
            <CheckCircle2 size={29} />
          </div>

          <h2 className="mt-4 text-lg font-semibold text-emerald-900">
            Aucune incohérence trouvée
          </h2>

          <p className="mt-1 text-sm text-emerald-800">
            Aucune anomalie ne correspond aux critères sélectionnés.
          </p>

          {(filtre !== "TOUS" || recherche) && (
            <button
              onClick={() => {
                setFiltre("TOUS");
                setRecherche("");
              }}
              className="mt-4 rounded-xl border border-emerald-200 bg-white px-4 py-2 text-sm font-semibold text-emerald-900 transition hover:bg-emerald-100"
            >
              Réinitialiser les filtres
            </button>
          )}
        </section>
      ) : (
        <section className="space-y-4">
          {incoherencesFiltrees.map((item, index) => {
            const regle = item.regle ?? item.type ?? item.nature;
            const references = extraireReferences(item);

            return (
              <article
                key={`${regle}-${index}`}
                className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm transition duration-200 hover:border-orange-200 hover:shadow-md"
              >
                <div className="flex flex-col justify-between gap-3 border-b border-stone-100 p-5 sm:flex-row sm:items-start">
                  <div className="flex min-w-0 gap-3">
                    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-orange-800">
                      <AlertTriangle size={21} />
                    </div>

                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <h2 className="font-semibold text-stone-900">
                          {titreRegle(regle)}
                        </h2>

                        <span
                          className={`rounded-full border px-2.5 py-1 text-xs font-semibold ${couleurRegle(
                            regle
                          )}`}
                        >
                          À vérifier
                        </span>
                      </div>

                      <p className="mt-2 text-sm leading-relaxed text-stone-600">
                        {item.message || "Une incohérence a été détectée."}
                      </p>
                    </div>
                  </div>

                  {item.type_ressource && (
                    <span className="shrink-0 self-start rounded-lg border border-stone-200 bg-stone-50 px-3 py-2 text-xs font-semibold text-stone-700">
                      {item.type_ressource}
                    </span>
                  )}
                </div>

                {(item.centre_nom || item.quantite_totale != null) && (
                  <div className="grid gap-3 border-b border-stone-100 bg-stone-50/40 p-5 sm:grid-cols-2">
                    {item.centre_nom && (
                      <div>
                        <p className="text-xs uppercase tracking-wide text-stone-400">
                          Centre concerné
                        </p>
                        <p className="mt-1 font-medium text-stone-800">
                          {item.centre_nom}
                        </p>
                      </div>
                    )}

                    {item.quantite_totale != null && (
                      <div>
                        <p className="text-xs uppercase tracking-wide text-stone-400">
                          Quantité détectée
                        </p>
                        <p className="mt-1 font-semibold tabular-nums text-stone-800">
                          {fmtNombre(item.quantite_totale)}
                        </p>
                      </div>
                    )}
                  </div>
                )}

                <div className="p-5">
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-stone-800">
                      Lots concernés
                    </h3>

                    <span className="rounded-full bg-stone-100 px-2.5 py-1 text-xs font-medium text-stone-600">
                      {references.length} lot(s)
                    </span>
                  </div>

                  {references.length === 0 ? (
                    <p className="rounded-xl bg-stone-50 p-4 text-sm text-stone-500">
                      Aucune référence de lot n'est associée à cette
                      incohérence.
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {references.map((lot, lotIndex) => (
                        <div
                          key={`${lot.id_lot}-${lotIndex}`}
                          className="flex flex-col justify-between gap-2 rounded-xl border border-stone-100 bg-stone-50 p-3 transition hover:border-orange-200 hover:bg-orange-50/40 sm:flex-row sm:items-center"
                        >
                          <div className="min-w-0">
                            <p className="font-semibold text-stone-800">
                              {lot.id_lot}
                            </p>

                            <p className="mt-1 text-xs text-stone-500">
                              {lot.centre_nom ||
                                item.centre_nom ||
                                "Centre non précisé"}

                              {lot.quantite != null
                                ? ` · ${fmtNombre(lot.quantite)}`
                                : ""}
                            </p>
                          </div>

                          <Link
                            to={lienVersLot(lot.id_lot, {
                              ...item,
                              centre_nom: lot.centre_nom ?? item.centre_nom,
                            })}
                            className="inline-flex items-center gap-2 self-start rounded-lg px-3 py-2 text-sm font-semibold text-orange-800 transition hover:bg-orange-100 hover:text-orange-950 sm:self-auto"
                          >
                            Examiner le lot
                            <ExternalLink size={15} />
                          </Link>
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

      <section className="rounded-2xl border border-blue-200 bg-gradient-to-br from-blue-50 to-white p-5">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-blue-100 p-2 text-blue-800">
            <Info className="h-5 w-5" />
          </div>

          <div>
            <h2 className="font-semibold text-blue-950">
              À propos de l'analyse
            </h2>

            <p className="mt-1 text-sm leading-relaxed text-blue-900">
              Les incohérences sont des signaux de vérification. Une valeur
              inhabituelle ou un doublon potentiel ne signifie pas
              automatiquement qu'une erreur a été commise. Vérifiez les
              informations du lot avant de les modifier.
            </p>
          </div>
        </div>
      </section>
    </main>
  );
}
