
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  Edit3,
  Plus,
  RefreshCw,
  Save,
  Search,
  ShieldCheck,
  Trash2,
  X,
  Download,
} from "lucide-react";
import { api } from "../api";
import { fmtNombre } from "../niveaux";
import { telechargerCsv } from "../exportCsv";

const normaliserListe = (data) => {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.results)) return data.results;
  return [];
};

const normaliserTexte = (texte) =>
  String(texte ?? "").trim().toLocaleLowerCase("fr");

const messageErreur = (erreur) => {
  if (!erreur) return "Une erreur est survenue.";
  if (typeof erreur === "string") return erreur;

  if (typeof erreur === "object") {
    const premiereCle = Object.keys(erreur)[0];
    const valeur = erreur[premiereCle];

    if (Array.isArray(valeur)) return valeur[0];
    if (typeof valeur === "string") return valeur;
    if (premiereCle) return `${premiereCle} : ${String(valeur)}`;
  }

  return erreur.message || "Une erreur est survenue.";
};

const formatValeur = (valeur) => fmtNombre(Number(valeur ?? 0));

export default function SeuilsStock() {
  const [seuils, setSeuils] = useState([]);
  const [lots, setLots] = useState([]);

  const [chargement, setChargement] = useState(true);
  const [actualisation, setActualisation] = useState(false);
  const [erreur, setErreur] = useState("");
  const [notification, setNotification] = useState(null);

  const [recherche, setRecherche] = useState("");
  const [modeFormulaire, setModeFormulaire] = useState(null);
  const [seuilEnEdition, setSeuilEnEdition] = useState(null);

  const [typeRessource, setTypeRessource] = useState("");
  const [seuilCritique, setSeuilCritique] = useState("");
  const [sauvegarde, setSauvegarde] = useState(false);

  const [suppression, setSuppression] = useState(null);
  const [suppressionEnCours, setSuppressionEnCours] = useState(false);

  const notifier = (type, texte) => {
    setNotification({ type, texte });
    window.setTimeout(() => setNotification(null), 4000);
  };

  const charger = useCallback(async (silencieux = false) => {
    if (silencieux) setActualisation(true);
    else setChargement(true);

    setErreur("");

    try {
      const [seuilsData, lotsData] = await Promise.all([
        api.get("/ressources/seuils/"),
        api.get("/ressources/lots/"),
      ]);

      setSeuils(normaliserListe(seuilsData));
      setLots(normaliserListe(lotsData));
    } catch (e) {
      setErreur(messageErreur(e) || "Impossible de charger les seuils.");
    } finally {
      setChargement(false);
      setActualisation(false);
    }
  }, []);

  useEffect(() => {
    charger();
  }, [charger]);

  const typesDisponibles = useMemo(() => {
    const types = lots
      .map((lot) => String(lot.type_ressource ?? "").trim())
      .filter(Boolean);

    return [...new Map(
      types.map((type) => [normaliserTexte(type), type])
    ).values()].sort((a, b) => a.localeCompare(b, "fr"));
  }, [lots]);

  const typesSansSeuil = useMemo(() => {
    const typesDejaConfigures = new Set(
      seuils.map((seuil) => normaliserTexte(seuil.type_ressource))
    );

    return typesDisponibles.filter(
      (type) => !typesDejaConfigures.has(normaliserTexte(type))
    );
  }, [typesDisponibles, seuils]);

  const seuilsFiltres = useMemo(() => {
    const terme = normaliserTexte(recherche);

    return seuils.filter((seuil) =>
      normaliserTexte(seuil.type_ressource).includes(terme)
    );
  }, [seuils, recherche]);

  const statistiques = useMemo(() => ({
    total: seuils.length,
    sansSeuil: typesSansSeuil.length,
    typesSuivis: new Set(
      seuils.map((seuil) => normaliserTexte(seuil.type_ressource))
    ).size,
  }), [seuils, typesSansSeuil]);

  const reinitialiserFormulaire = () => {
    setModeFormulaire(null);
    setSeuilEnEdition(null);
    setTypeRessource("");
    setSeuilCritique("");
    setErreur("");
  };

  const ouvrirCreation = (type = "") => {
    setErreur("");
    setSeuilEnEdition(null);
    setTypeRessource(type);
    setSeuilCritique("");
    setModeFormulaire("creation");
  };

  const ouvrirEdition = (seuil) => {
    setErreur("");
    setSeuilEnEdition(seuil);
    setTypeRessource(seuil.type_ressource);
    setSeuilCritique(String(seuil.seuil_critique));
    setModeFormulaire("edition");
  };

  const verifierFormulaire = () => {
    const type = typeRessource.trim();
    const valeur = Number(seuilCritique);

    if (!type) {
      setErreur("Le type de ressource est obligatoire.");
      return false;
    }

    if (type.length > 100) {
      setErreur("Le type de ressource ne doit pas dépasser 100 caractères.");
      return false;
    }

    if (!seuilCritique.trim() || !Number.isFinite(valeur) || valeur <= 0) {
      setErreur("Le seuil critique doit être un nombre strictement positif.");
      return false;
    }

    const doublon = seuils.find((seuil) => {
      if (seuil.id === seuilEnEdition?.id) return false;

      return normaliserTexte(seuil.type_ressource) === normaliserTexte(type);
    });

    if (doublon) {
      setErreur("Un seuil existe déjà pour ce type de ressource.");
      return false;
    }

    return true;
  };

  const enregistrer = async (event) => {
    event.preventDefault();
    setErreur("");

    if (!verifierFormulaire()) return;

    setSauvegarde(true);

    const donnees = {
      type_ressource: typeRessource.trim(),
      seuil_critique: Number(seuilCritique),
    };

    try {
      if (modeFormulaire === "edition" && seuilEnEdition?.id) {
        await api.put(
          `/ressources/seuils/${seuilEnEdition.id}/`,
          donnees
        );
        notifier("success", "Seuil modifié avec succès.");
      } else {
        await api.post("/ressources/seuils/", donnees);
        notifier("success", "Nouveau seuil ajouté avec succès.");
      }

      reinitialiserFormulaire();
      await charger(true);
    } catch (e) {
      setErreur(messageErreur(e));
    } finally {
      setSauvegarde(false);
    }
  };

  const confirmerSuppression = async () => {
    if (!suppression?.id) return;

    setSuppressionEnCours(true);
    setErreur("");

    try {
      await api.delete(`/ressources/seuils/${suppression.id}/`);
      notifier("success", "Seuil supprimé avec succès.");
      setSuppression(null);
      await charger(true);
    } catch (e) {
      setErreur(messageErreur(e));
    } finally {
      setSuppressionEnCours(false);
    }
  };

  const exporter = () => {
    if (!seuilsFiltres.length) return;

    const lignes = seuilsFiltres.map((seuil) => ({
      "Type de ressource": seuil.type_ressource ?? "",
      "Seuil critique": seuil.seuil_critique ?? "",
      Identifiant: seuil.id ?? "",
    }));

    telechargerCsv(lignes, "seuils-stock.csv");
  };

  if (chargement) {
    return (
      <div className="flex min-h-64 items-center justify-center text-stone-500">
        <RefreshCw className="mr-2 h-5 w-5 animate-spin" />
        Chargement des seuils...
      </div>
    );
  }

  return (
    <main className="space-y-6">
      <header className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <p className="text-sm font-semibold uppercase tracking-widest text-orange-700">
            Paramètres de surveillance
          </p>
          <h1 className="mt-1 font-[Fraunces] text-3xl font-semibold text-stone-900">
            Seuils de stock
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-stone-500">
            Définis la quantité minimale souhaitée pour chaque type de
            ressource. Les seuils alimentent automatiquement les alertes de
            pénurie.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => charger(true)}
            disabled={actualisation}
            className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm font-semibold text-stone-700 shadow-sm transition hover:border-orange-200 hover:bg-orange-50 hover:text-orange-900 disabled:opacity-50"
          >
            <RefreshCw
              size={16}
              className={actualisation ? "animate-spin" : ""}
            />
            Actualiser
          </button>

          <button
            onClick={() => ouvrirCreation()}
            className="btn-primary inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:-translate-y-0.5 hover:shadow-md"
          >
            <Plus size={17} />
            Ajouter un seuil
          </button>
        </div>
      </header>

      {notification && (
        <div
          role="status"
          className={`flex items-center gap-2 rounded-xl border p-3 text-sm shadow-sm ${
            notification.type === "success"
              ? "border-emerald-200 bg-emerald-50 text-emerald-800"
              : "border-red-200 bg-red-50 text-red-800"
          }`}
        >
          <Check size={17} />
          {notification.texte}
        </div>
      )}

      {erreur && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800"
        >
          <AlertTriangle size={17} className="mt-0.5 shrink-0" />
          <span>{erreur}</span>
          <button
            onClick={() => setErreur("")}
            className="ml-auto text-red-700 transition hover:text-red-950"
            aria-label="Fermer le message d'erreur"
          >
            <X size={17} />
          </button>
        </div>
      )}

      <section className="grid gap-3 sm:grid-cols-3">
        <div className="group rounded-2xl border border-stone-200 bg-white p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-emerald-200 hover:shadow-md">
          <div className="flex items-center justify-between">
            <p className="text-sm text-stone-500">Seuils configurés</p>
            <div className="rounded-xl bg-emerald-50 p-2 text-emerald-700 transition group-hover:scale-110">
              <ShieldCheck className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tabular-nums text-stone-900">
            {statistiques.total}
          </p>
          <p className="mt-1 text-xs text-stone-500">
            Types de ressources suivis
          </p>
        </div>

        <div className="group rounded-2xl border border-stone-200 bg-white p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-amber-200 hover:shadow-md">
          <div className="flex items-center justify-between">
            <p className="text-sm text-stone-500">Sans seuil</p>
            <div className="rounded-xl bg-amber-50 p-2 text-amber-700 transition group-hover:scale-110">
              <AlertTriangle className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tabular-nums text-stone-900">
            {statistiques.sansSeuil}
          </p>
          <p className="mt-1 text-xs text-stone-500">
            Types présents dans les lots mais non configurés
          </p>
        </div>

        <div className="group rounded-2xl border border-stone-200 bg-white p-5 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-orange-200 hover:shadow-md">
          <div className="flex items-center justify-between">
            <p className="text-sm text-stone-500">Types détectés</p>
            <div className="rounded-xl bg-orange-50 p-2 text-orange-700 transition group-hover:scale-110">
              <Search className="h-5 w-5" />
            </div>
          </div>
          <p className="mt-3 text-3xl font-semibold tabular-nums text-stone-900">
            {statistiques.typesSuivis + statistiques.sansSeuil}
          </p>
          <p className="mt-1 text-xs text-stone-500">
            Types différents présents dans les stocks ou les seuils
          </p>
        </div>
      </section>

      {typesSansSeuil.length > 0 && (
        <section className="rounded-2xl border border-amber-200 bg-gradient-to-br from-amber-50 to-white p-5 shadow-sm">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
            <div>
              <div className="flex items-center gap-2">
                <AlertTriangle size={19} className="text-amber-800" />
                <h2 className="font-semibold text-amber-950">
                  Types sans seuil configuré
                </h2>
              </div>
              <p className="mt-1 text-sm text-amber-900">
                Ces ressources existent dans tes lots, mais ne sont pas encore
                surveillées par un seuil critique.
              </p>
            </div>
            <span className="rounded-full border border-amber-200 bg-white px-3 py-1 text-xs font-semibold text-amber-900 shadow-sm">
              {typesSansSeuil.length} à configurer
            </span>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            {typesSansSeuil.map((type) => (
              <button
                key={normaliserTexte(type)}
                onClick={() => ouvrirCreation(type)}
                className="inline-flex items-center gap-2 rounded-xl border border-amber-200 bg-white px-3 py-2 text-sm font-medium text-amber-950 shadow-sm transition hover:-translate-y-0.5 hover:border-amber-400 hover:bg-amber-100 hover:shadow"
              >
                <Plus size={15} />
                {type}
              </button>
            ))}
          </div>
        </section>
      )}

      {modeFormulaire && (
        <section
          className="overflow-hidden rounded-2xl border border-orange-200 bg-white shadow-md"
          aria-labelledby="titre-formulaire-seuil"
        >
          <div className="flex items-center justify-between border-b border-orange-100 bg-gradient-to-r from-orange-50 to-white px-5 py-4">
            <div>
              <h2
                id="titre-formulaire-seuil"
                className="font-semibold text-stone-900"
              >
                {modeFormulaire === "edition"
                  ? "Modifier le seuil"
                  : "Nouveau seuil de stock"}
              </h2>
              <p className="mt-1 text-xs text-stone-500">
                Un seul seuil est autorisé par type de ressource.
              </p>
            </div>

            <button
              onClick={reinitialiserFormulaire}
              className="rounded-lg p-2 text-stone-500 transition hover:bg-stone-100 hover:text-stone-900"
              aria-label="Fermer le formulaire"
            >
              <X size={19} />
            </button>
          </div>

          <form onSubmit={enregistrer} className="space-y-4 p-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label
                  htmlFor="type-ressource-seuil"
                  className="mb-2 block text-sm font-semibold text-stone-700"
                >
                  Type de ressource
                </label>

                <input
                  id="type-ressource-seuil"
                  type="text"
                  list="types-ressources"
                  maxLength={100}
                  value={typeRessource}
                  onChange={(e) => setTypeRessource(e.target.value)}
                  placeholder="Ex. Farine, huile, sucre..."
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-sm outline-none transition focus:border-orange-500 focus:bg-white focus:ring-2 focus:ring-orange-100"
                />

                <datalist id="types-ressources">
                  {typesDisponibles.map((type) => (
                    <option key={type} value={type} />
                  ))}
                </datalist>

                <p className="mt-1.5 text-xs text-stone-400">
                  Tu peux sélectionner un type existant ou saisir un nouveau
                  type.
                </p>
              </div>

              <div>
                <label
                  htmlFor="seuil-critique"
                  className="mb-2 block text-sm font-semibold text-stone-700"
                >
                  Seuil critique
                </label>

                <input
                  id="seuil-critique"
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={seuilCritique}
                  onChange={(e) => setSeuilCritique(e.target.value)}
                  placeholder="Ex. 500"
                  required
                  className="w-full rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-sm outline-none transition focus:border-orange-500 focus:bg-white focus:ring-2 focus:ring-orange-100"
                />

                <p className="mt-1.5 text-xs text-stone-400">
                  Quantité minimale globale souhaitée, tous centres confondus.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap justify-end gap-2 border-t border-stone-100 pt-4">
              <button
                type="button"
                onClick={reinitialiserFormulaire}
                disabled={sauvegarde}
                className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-semibold text-stone-600 transition hover:bg-stone-50 disabled:opacity-50"
              >
                Annuler
              </button>

              <button
                type="submit"
                disabled={sauvegarde}
                className="btn-primary inline-flex items-center gap-2 rounded-xl px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:shadow-md disabled:opacity-60"
              >
                {sauvegarde ? (
                  <RefreshCw size={16} className="animate-spin" />
                ) : (
                  <Save size={16} />
                )}
                {sauvegarde ? "Enregistrement..." : "Enregistrer"}
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-sm">
        <div className="flex flex-col justify-between gap-3 border-b border-stone-100 p-5 sm:flex-row sm:items-center">
          <div>
            <h2 className="font-semibold text-stone-900">
              Liste des seuils configurés
            </h2>
            <p className="mt-1 text-sm text-stone-500">
              {seuilsFiltres.length} seuil(s) affiché(s) sur {seuils.length}
            </p>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative w-full sm:w-64">
              <Search
                size={16}
                className="absolute left-3 top-1/2 -translate-y-1/2 text-stone-400"
              />
              <input
                type="search"
                value={recherche}
                onChange={(e) => setRecherche(e.target.value)}
                placeholder="Rechercher un type..."
                className="w-full rounded-xl border border-stone-200 bg-stone-50 py-2.5 pl-9 pr-3 text-sm outline-none transition focus:border-orange-500 focus:bg-white focus:ring-2 focus:ring-orange-100"
              />
              {recherche && (
                <button
                  type="button"
                  onClick={() => setRecherche("")}
                  aria-label="Effacer la recherche"
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-stone-400 transition hover:text-stone-800"
                >
                  <X size={15} />
                </button>
              )}
            </div>

            <button
              onClick={exporter}
              disabled={seuilsFiltres.length === 0}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm font-semibold text-stone-700 shadow-sm transition hover:border-orange-200 hover:bg-orange-50 hover:text-orange-900 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Download size={16} />
              Exporter
            </button>
          </div>
        </div>

        {seuilsFiltres.length === 0 ? (
          <div className="px-5 py-12 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-stone-100 text-stone-500">
              <ShieldCheck size={23} />
            </div>
            <h3 className="mt-3 font-semibold text-stone-800">
              {seuils.length === 0
                ? "Aucun seuil configuré"
                : "Aucun résultat"}
            </h3>
            <p className="mx-auto mt-1 max-w-md text-sm text-stone-500">
              {seuils.length === 0
                ? "Ajoute un seuil critique pour commencer à surveiller les stocks."
                : "Aucun type de ressource ne correspond à ta recherche."}
            </p>

            {seuils.length === 0 && (
              <button
                onClick={() => ouvrirCreation()}
                className="btn-primary mt-4 inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold text-white transition hover:-translate-y-0.5 hover:shadow-md"
              >
                <Plus size={16} />
                Ajouter le premier seuil
              </button>
            )}
          </div>
        ) : (
          <>
            <div className="hidden grid-cols-[1fr_180px_150px] gap-4 bg-stone-50 px-5 py-3 text-xs font-semibold uppercase tracking-wide text-stone-400 md:grid">
              <span>Type de ressource</span>
              <span>Seuil critique</span>
              <span className="text-right">Actions</span>
            </div>

            <div className="divide-y divide-stone-100">
              {seuilsFiltres.map((seuil) => (
                <div
                  key={seuil.id}
                  className="grid gap-3 px-5 py-4 transition duration-150 hover:bg-orange-50/40 md:grid-cols-[1fr_180px_150px] md:items-center md:gap-4"
                >
                  <div className="min-w-0">
                    <p className="font-semibold text-stone-900">
                      {seuil.type_ressource}
                    </p>
                    <p className="mt-1 text-xs text-stone-400">
                      Identifiant du seuil : #{seuil.id}
                    </p>
                  </div>

                  <div>
                    <span className="text-xs text-stone-400 md:hidden">
                      Seuil critique
                    </span>
                    <p className="font-semibold tabular-nums text-orange-800">
                      {formatValeur(seuil.seuil_critique)}
                    </p>
                  </div>

                  <div className="flex items-center justify-end gap-2">
                    <button
                      onClick={() => ouvrirEdition(seuil)}
                      title="Modifier ce seuil"
                      aria-label={`Modifier le seuil de ${seuil.type_ressource}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-stone-200 px-3 py-2 text-xs font-semibold text-stone-700 transition hover:border-orange-300 hover:bg-orange-50 hover:text-orange-900"
                    >
                      <Edit3 size={14} />
                      Modifier
                    </button>

                    <button
                      onClick={() => setSuppression(seuil)}
                      title="Supprimer ce seuil"
                      aria-label={`Supprimer le seuil de ${seuil.type_ressource}`}
                      className="rounded-lg border border-red-100 p-2 text-red-600 transition hover:border-red-200 hover:bg-red-50"
                    >
                      <Trash2 size={15} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </section>

      <section className="rounded-2xl border border-stone-200 bg-gradient-to-br from-stone-50 to-white p-5">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-orange-50 p-2 text-orange-800">
            <AlertTriangle size={18} />
          </div>
          <div>
            <h2 className="font-semibold text-stone-900">
              Fonctionnement des seuils
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-stone-600">
              Chaque seuil est associé à un type de ressource et s'applique à
              l'ensemble des centres de distribution. Lorsqu'une quantité de
              stock passe sous ce seuil, le moteur d'analyse peut générer une
              alerte de pénurie.
            </p>
            <Link
              to="/ressources/alertes"
              className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-orange-800 transition hover:gap-2 hover:text-orange-950"
            >
              Consulter les alertes
              <ChevronDown size={15} className="-rotate-90" />
            </Link>
          </div>
        </div>
      </section>

      {suppression && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-stone-950/50 p-4 backdrop-blur-sm"
          role="presentation"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget && !suppressionEnCours) {
              setSuppression(null);
            }
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="titre-suppression-seuil"
            className="w-full max-w-md rounded-2xl border border-stone-100 bg-white p-6 shadow-2xl"
          >
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-red-50 text-red-700">
              <Trash2 size={21} />
            </div>

            <h2
              id="titre-suppression-seuil"
              className="mt-4 text-lg font-semibold text-stone-900"
            >
              Supprimer ce seuil ?
            </h2>

            <p className="mt-2 text-sm leading-relaxed text-stone-600">
              Tu vas supprimer le seuil critique de{" "}
              <strong>{suppression.type_ressource}</strong>, actuellement fixé
              à{" "}
              <strong>{formatValeur(suppression.seuil_critique)}</strong>.
            </p>

            <p className="mt-2 text-xs text-red-700">
              Les alertes de cette ressource ne pourront plus être calculées à
              partir de ce seuil tant qu'il ne sera pas recréé.
            </p>

            <div className="mt-6 flex justify-end gap-2">
              <button
                onClick={() => setSuppression(null)}
                disabled={suppressionEnCours}
                className="rounded-xl border border-stone-200 px-4 py-2.5 text-sm font-semibold text-stone-600 transition hover:bg-stone-50 disabled:opacity-50"
              >
                Annuler
              </button>

              <button
                onClick={confirmerSuppression}
                disabled={suppressionEnCours}
                className="inline-flex items-center gap-2 rounded-xl bg-red-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-red-800 disabled:opacity-60"
              >
                {suppressionEnCours && (
                  <RefreshCw size={15} className="animate-spin" />
                )}
                Supprimer
              </button>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
