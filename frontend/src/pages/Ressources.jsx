
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  AlertTriangle, Check, Clock, Pencil, Plus, RefreshCw, Trash2,
  Package, Warehouse, TrendingDown, CalendarDays, ArrowRight,
  Printer, Activity, Info, ChevronRight, ShieldCheck, CircleAlert,
} from "lucide-react";
import { api } from "../api.js";

const ETATS = [
  ["", "Tous"],
  ["CONFORME", "Conformes"],
  ["NON_CONFORME", "Non conformes"],
  ["PERIME", "Périmés"],
];

const BADGES = {
  CONFORME: "bg-emerald-100 text-emerald-700",
  NON_CONFORME: "bg-amber-100 text-amber-700",
  PERIME: "bg-rose-100 text-rose-700",
};

const fmtNombre = (n) =>
  Number(n || 0).toLocaleString("fr-FR", { maximumFractionDigits: 2 });

const fmtPrix = (n) =>
  `${Number(n || 0).toLocaleString("fr-FR", {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  })} DT`;

const fmtDate = (d) =>
  d ? new Date(`${d}T00:00:00`).toLocaleDateString("fr-FR") : "—";

const joursAvantPeremption = (d) => {
  if (!d) return null;
  const aujourd = new Date();
  aujourd.setHours(0, 0, 0, 0);
  return Math.round(
    (new Date(`${d}T00:00:00`) - aujourd) / 86400000
  );
};

const debutJour = () => {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
};

const additionner = (liste, champ) =>
  liste.reduce((total, item) => total + Number(item[champ] || 0), 0);

function CarteKPI({ titre, valeur, detail, icon: Icon, couleur = "terracotta" }) {
  const couleurs = {
    terracotta: "bg-orange-50 text-orange-700",
    vert: "bg-emerald-50 text-emerald-700",
    ambre: "bg-amber-50 text-amber-700",
    rouge: "bg-rose-50 text-rose-700",
    brun: "bg-stone-100 text-stone-700",
  };

  return (
    <div className="rounded-3xl border border-stone-100 bg-white p-5 shadow-sm transition duration-300 hover:-translate-y-1 hover:shadow-lg">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-wider text-stone-400">
            {titre}
          </p>
          <p className="mt-3 text-3xl font-extrabold tracking-tight text-stone-800">
            {valeur}
          </p>
          {detail && (
            <p className="mt-1 text-xs text-stone-500">{detail}</p>
          )}
        </div>
        <span className={`grid h-11 w-11 shrink-0 place-items-center rounded-2xl ${couleurs[couleur]}`}>
          <Icon size={21} />
        </span>
      </div>
    </div>
  );
}

function Barre({ valeur, couleur = "bg-orange-500" }) {
  const largeur = Math.max(0, Math.min(100, Number(valeur) || 0));
  return (
    <div className="h-2.5 overflow-hidden rounded-full bg-stone-100">
      <div
        className={`h-full rounded-full transition-all duration-700 ${couleur}`}
        style={{ width: `${largeur}%` }}
      />
    </div>
  );
}

function JaugeSante({ score }) {
  const rayon = 27;
  const circonference = 2 * Math.PI * rayon;
  const progression = circonference * (1 - score / 100);

  return (
    <div className="relative grid h-[76px] w-[76px] shrink-0 place-items-center">
      <svg viewBox="0 0 72 72" className="h-full w-full -rotate-90">
        <circle
          cx="36" cy="36" r={rayon}
          fill="none" stroke="#f0ece7" strokeWidth="7"
        />
        <circle
          cx="36" cy="36" r={rayon}
          fill="none"
          stroke={score >= 80 ? "#27845b" : score >= 55 ? "#d18a32" : "#c65d4b"}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circonference}
          strokeDashoffset={progression}
          className="transition-all duration-700"
        />
      </svg>
      <span className="absolute text-lg font-extrabold text-stone-800">
        {score}
      </span>
    </div>
  );
}

function MiniBarres({ donnees }) {
  const maximum = Math.max(1, ...donnees.map((d) => d.quantite));

  return (
    <div className="flex h-28 items-end gap-2">
      {donnees.map((d) => (
        <div key={d.label} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-2">
          <div className="flex h-full w-full items-end overflow-hidden rounded-t-lg bg-stone-50">
            <div
              className="w-full rounded-t-lg bg-orange-400 transition-all duration-700"
              style={{ height: `${Math.max(3, (d.quantite / maximum) * 100)}%` }}
              title={`${d.label} : ${fmtNombre(d.quantite)}`}
            />
          </div>
          <span className="w-full truncate text-center text-[10px] font-semibold text-stone-400">
            {d.label}
          </span>
        </div>
      ))}
    </div>
  );
}

function SectionTitre({ titre, description, action }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h2 className="text-lg font-extrabold text-stone-800">{titre}</h2>
        {description && (
          <p className="mt-1 text-sm text-stone-500">{description}</p>
        )}
      </div>
      {action}
    </div>
  );
}

export default function Ressources() {
  const location = useLocation();
  const navigate = useNavigate();

  const [lots, setLots] = useState([]);
  const [resume, setResume] = useState(null);
  const [centres, setCentres] = useState([]);
  const [alertes, setAlertes] = useState([]);
  const [incoherences, setIncoherences] = useState([]);
  const [etat, setEtat] = useState("");
  const [centre, setCentre] = useState("");
  const [erreur, setErreur] = useState("");
  const [majA, setMajA] = useState(null);
  const [succes, setSucces] = useState("");
  const [aSupprimer, setASupprimer] = useState(null);
  const [suppression, setSuppression] = useState(false);
  const [afficherCalculs, setAfficherCalculs] = useState(false);

  const charger = useCallback(async () => {
    const params = new URLSearchParams();
    if (etat) params.set("etat", etat);
    if (centre) params.set("centre", centre);
    const qs = params.toString();

    try {
      const [listeLots, chiffres] = await Promise.all([
        api.get(`/ressources/lots/${qs ? `?${qs}` : ""}`),
        api.get("/ressources/lots/resume/"),
      ]);

      setLots(Array.isArray(listeLots) ? listeLots : []);
      setResume(chiffres);
      setMajA(new Date());
      setErreur("");
    } catch {
      setErreur("Impossible de charger les ressources. Vérifiez votre connexion.");
    }
  }, [etat, centre]);

  const chargerIndicateurs = useCallback(async () => {
    try {
      const [a, i] = await Promise.allSettled([
        api.get("/ressources/alertes/"),
        api.get("/ressources/incoherences/"),
      ]);

      if (a.status === "fulfilled") {
        const donnees = a.value;
        setAlertes(
          Array.isArray(donnees)
            ? donnees
            : donnees?.alertes || []
        );
      }

      if (i.status === "fulfilled") {
        const donnees = i.value;
        setIncoherences(
          Array.isArray(donnees)
            ? donnees
            : donnees?.incoherences || []
        );
      }
    } catch {
      // Les indicateurs secondaires ne bloquent pas le tableau de bord.
    }
  }, []);

  useEffect(() => {
    charger();
    chargerIndicateurs();
    const minuteur = setInterval(() => {
      charger();
      chargerIndicateurs();
    }, 10000);
    return () => clearInterval(minuteur);
  }, [charger, chargerIndicateurs]);

  useEffect(() => {
    api.get("/ressources/centres/")
      .then((data) => setCentres(Array.isArray(data) ? data : []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const message = location.state?.message;
    if (message) {
      setSucces(message);
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location, navigate]);

  useEffect(() => {
    if (!succes) return;
    const minuteur = setTimeout(() => setSucces(""), 4000);
    return () => clearTimeout(minuteur);
  }, [succes]);

  useEffect(() => {
    if (!aSupprimer || suppression) return;
    const fermer = (e) => {
      if (e.key === "Escape") setASupprimer(null);
    };
    window.addEventListener("keydown", fermer);
    return () => window.removeEventListener("keydown", fermer);
  }, [aSupprimer, suppression]);

  const toutesLesDonnees = useMemo(() => {
    const aujourd = debutJour();
    const actifs = lots.filter((l) => l.etat !== "PERIME");
    const conformes = lots.filter((l) => l.etat === "CONFORME");
    const nonConformes = lots.filter((l) => l.etat === "NON_CONFORME");
    const perimes = lots.filter((l) => l.etat === "PERIME");

    const expirant = lots.filter((l) => {
      const jours = joursAvantPeremption(l.date_peremption);
      return jours !== null && jours >= 0 && jours <= 30;
    });

    const quantiteTotale = additionner(lots, "quantite_totale_lot");
    const quantiteConforme = additionner(conformes, "quantite_totale_lot");
    const quantiteNonConforme = additionner(nonConformes, "quantite_totale_lot");
    const quantitePerimee = additionner(perimes, "quantite_totale_lot");
    const quantiteExpirant = additionner(expirant, "quantite_totale_lot");

    const valeurTotale = lots.reduce(
      (s, l) =>
        s +
        Number(l.quantite_totale_lot || 0) *
          Number(l.prix_achat_etat || 0),
      0
    );

    const santeGlobale =
      quantiteTotale > 0
        ? Math.round(
            Math.max(
              0,
              Math.min(
                100,
                100 -
                  (quantitePerimee / quantiteTotale) * 40 -
                  (quantiteNonConforme / quantiteTotale) * 35 -
                  (quantiteExpirant / quantiteTotale) * 25
              )
            )
          )
        : 0;

    const centresCalcules = centres.map((c) => {
      const lotsCentre = lots.filter(
        (l) => String(l.centre) === String(c.id)
      );
      const quantite = additionner(lotsCentre, "quantite_totale_lot");
      const capacite = Number(c.capacite_stockage || 0);
      const occupation = capacite > 0 ? (quantite / capacite) * 100 : null;

      const qPerimee = additionner(
        lotsCentre.filter((l) => l.etat === "PERIME"),
        "quantite_totale_lot"
      );
      const qNonConforme = additionner(
        lotsCentre.filter((l) => l.etat === "NON_CONFORME"),
        "quantite_totale_lot"
      );
      const qExpirant = additionner(
        lotsCentre.filter((l) => {
          const j = joursAvantPeremption(l.date_peremption);
          return j !== null && j >= 0 && j <= 30;
        }),
        "quantite_totale_lot"
      );

      const sante =
        quantite > 0
          ? Math.round(
              Math.max(
                0,
                Math.min(
                  100,
                  100 -
                    (qPerimee / quantite) * 40 -
                    (qNonConforme / quantite) * 35 -
                    (qExpirant / quantite) * 25
                )
              )
            )
          : 100;

      return {
        ...c,
        lots: lotsCentre,
        quantite,
        capacite,
        occupation,
        sante,
        qPerimee,
        qNonConforme,
      };
    });

    const prochainesSemaines = Array.from({ length: 5 }, (_, index) => {
      const debut = new Date(aujourd);
      debut.setDate(debut.getDate() + index * 7);
      const fin = new Date(debut);
      fin.setDate(fin.getDate() + 7);

      const lotsSemaine = lots.filter((l) => {
        const j = joursAvantPeremption(l.date_peremption);
        return j !== null && j >= index * 7 && j < (index + 1) * 7;
      });

      return {
        label: index === 0 ? "Cette semaine" : `Semaine ${index + 1}`,
        dateDebut: debut,
        quantite: additionner(lotsSemaine, "quantite_totale_lot"),
        nombre: lotsSemaine.length,
        lots: lotsSemaine,
      };
    });

    const types = [...new Set(lots.map((l) => l.type_ressource).filter(Boolean))];
    const repartition = types
      .map((type) => ({
        label: type,
        quantite: additionner(
          lots.filter((l) => l.type_ressource === type),
          "quantite_totale_lot"
        ),
      }))
      .sort((a, b) => b.quantite - a.quantite)
      .slice(0, 6);

    return {
      actifs,
      conformes,
      nonConformes,
      perimes,
      expirant,
      quantiteTotale,
      quantiteConforme,
      quantiteNonConforme,
      quantitePerimee,
      quantiteExpirant,
      valeurTotale,
      santeGlobale,
      centresCalcules,
      prochainesSemaines,
      repartition,
    };
  }, [lots, centres]);

  const recommandations = useMemo(() => {
    const surcharges = toutesLesDonnees.centresCalcules
      .filter((c) => c.capacite > 0 && c.quantite > c.capacite)
      .sort((a, b) => b.quantite - b.capacite - (a.quantite - a.capacite));

    const disponibilites = toutesLesDonnees.centresCalcules
      .filter((c) => c.capacite > c.quantite && c.capacite > 0)
      .sort(
        (a, b) =>
          (b.capacite - b.quantite) - (a.capacite - a.quantite)
      );

    const resultats = [];

    surcharges.forEach((source) => {
      let excedent = source.quantite - source.capacite;

      disponibilites.forEach((destination) => {
        if (excedent <= 0) return;
        const placeLibre = destination.capacite - destination.quantite;
        if (placeLibre <= 0) return;

        const transfert = Math.min(excedent, placeLibre);
        if (transfert <= 0) return;

        resultats.push({
          source: source.nom,
          destination: destination.nom,
          quantite: transfert,
          excedentInitial: source.quantite - source.capacite,
          placeInitiale: placeLibre,
        });

        excedent -= transfert;
      });
    });

    return resultats;
  }, [toutesLesDonnees.centresCalcules]);

  const confirmerSuppression = async () => {
    const lot = aSupprimer;
    setSuppression(true);
    try {
      await api.delete(`/ressources/lots/${lot.id}/`);
      setSucces(`Le lot ${lot.id_lot} a bien été supprimé.`);
      await charger();
      chargerIndicateurs();
    } catch (e) {
      setErreur(e.detail || "Suppression impossible.");
    } finally {
      setSuppression(false);
      setASupprimer(null);
    }
  };

  const imprimer = () => window.print();

  const d = toutesLesDonnees;
  const cartes = [
    {
      titre: "Lots enregistrés",
      valeur: fmtNombre(resume?.nb_lots ?? lots.length),
      detail: `${fmtNombre(d.actifs.length)} lots non périmés`,
      icon: Package,
      couleur: "terracotta",
    },
    {
      titre: "Quantité totale",
      valeur: fmtNombre(d.quantiteTotale),
      detail: "Unités enregistrées",
      icon: Warehouse,
      couleur: "brun",
    },
    {
      titre: "Lots conformes",
      valeur: fmtNombre(resume?.nb_conformes ?? d.conformes.length),
      detail: `${d.quantiteTotale > 0 ? Math.round((d.quantiteConforme / d.quantiteTotale) * 100) : 0}% des quantités`,
      icon: ShieldCheck,
      couleur: "vert",
    },
    {
      titre: "À surveiller",
      valeur: fmtNombre(d.expirant.length + d.nonConformes.length + d.perimes.length),
      detail: "Péremption ou non-conformité",
      icon: AlertTriangle,
      couleur: "ambre",
    },
    {
      titre: "Valeur du stock",
      valeur: fmtPrix(d.valeurTotale),
      detail: "Quantité × prix d'achat unitaire",
      icon: Activity,
      couleur: "rouge",
    },
  ];

  return (
    <div className="space-y-8">
      {/* En-tête */}
      <div className="flex flex-wrap items-center justify-between gap-4 print:hidden">
        <div>
          <p className="mb-2 text-xs font-bold uppercase tracking-[0.2em] text-orange-700">
            Gestion logistique · TuniSupply
          </p>
          <h1 className="text-3xl font-extrabold tracking-tight text-stone-800 md:text-4xl">
            Ressources des centres
          </h1>
          <p className="mt-2 max-w-2xl text-sm text-stone-500">
            Vue d'ensemble des réserves subventionnées, de leur état et des dates de péremption.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={imprimer}
            className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-3 text-sm font-bold text-stone-600 transition hover:bg-stone-50"
          >
            <Printer size={17} /> Rapport
          </button>
          <Link
            to="/ressources/nouveau"
            className="inline-flex items-center gap-2 rounded-xl bg-orange-700 px-5 py-3 text-sm font-bold text-white shadow-lg shadow-orange-900/15 transition hover:bg-orange-800"
          >
            <Plus size={18} /> Ajouter un lot
          </Link>
        </div>
      </div>

      {majA && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-stone-400 print:hidden">
          <span className="inline-flex items-center gap-2">
            <span className="h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
            Actualisation automatique · {majA.toLocaleTimeString("fr-FR")}
          </span>
          <button
            onClick={() => {
              charger();
              chargerIndicateurs();
            }}
            className="inline-flex items-center gap-1.5 font-semibold text-stone-500 hover:text-orange-700"
          >
            <RefreshCw size={13} /> Actualiser maintenant
          </button>
        </div>
      )}

      {erreur && (
        <div role="alert" className="rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
          {erreur}
        </div>
      )}

      {/* KPIs */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {cartes.map((carte) => (
          <CarteKPI key={carte.titre} {...carte} />
        ))}
      </section>

      {/* Vue synthétique */}
      <section className="grid gap-5 xl:grid-cols-[1.25fr_0.75fr]">
        <div className="rounded-3xl border border-stone-100 bg-white p-6 shadow-sm">
          <SectionTitre
            titre="État général des réserves"
            description="Répartition des quantités par état de conformité"
          />

          <div className="mt-6 grid gap-6 sm:grid-cols-[auto_1fr] sm:items-center">
            <div className="mx-auto text-center">
              <JaugeSante score={d.santeGlobale} />
              <p className="mt-2 text-xs font-bold uppercase tracking-wider text-stone-400">
                Santé globale
              </p>
            </div>

            <div className="space-y-5">
              {[
                {
                  label: "Conformes",
                  q: d.quantiteConforme,
                  couleur: "bg-emerald-500",
                  pourcentage: d.quantiteTotale ? (d.quantiteConforme / d.quantiteTotale) * 100 : 0,
                },
                {
                  label: "Non conformes",
                  q: d.quantiteNonConforme,
                  couleur: "bg-amber-500",
                  pourcentage: d.quantiteTotale ? (d.quantiteNonConforme / d.quantiteTotale) * 100 : 0,
                },
                {
                  label: "Périmées",
                  q: d.quantitePerimee,
                  couleur: "bg-rose-500",
                  pourcentage: d.quantiteTotale ? (d.quantitePerimee / d.quantiteTotale) * 100 : 0,
                },
              ].map((item) => (
                <div key={item.label}>
                  <div className="mb-2 flex justify-between gap-3 text-sm">
                    <span className="font-semibold text-stone-600">{item.label}</span>
                    <span className="font-bold text-stone-800">
                      {fmtNombre(item.q)} · {Math.round(item.pourcentage)}%
                    </span>
                  </div>
                  <Barre valeur={item.pourcentage} couleur={item.couleur} />
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="rounded-3xl border border-stone-100 bg-white p-6 shadow-sm">
          <SectionTitre
            titre="Répartition par ressource"
            description="Les six types les plus présents en quantité"
          />
          {d.repartition.length ? (
            <MiniBarres donnees={d.repartition} />
          ) : (
            <div className="grid min-h-28 place-items-center text-center text-sm text-stone-400">
              Aucune donnée disponible pour le moment.
            </div>
          )}
        </div>
      </section>

      {/* Centres */}
      <section>
        <SectionTitre
          titre="État des centres de distribution"
          description="Occupation des capacités et santé des stocks par centre"
        />

        {d.centresCalcules.length === 0 ? (
          <div className="rounded-3xl border border-dashed border-stone-300 bg-white p-10 text-center">
            <Warehouse className="mx-auto mb-3 text-stone-300" size={32} />
            <p className="font-bold text-stone-600">Aucun centre enregistré</p>
            <p className="mt-1 text-sm text-stone-400">
              Les centres apparaîtront ici dès qu'ils seront disponibles.
            </p>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {d.centresCalcules.map((c) => {
              const depasse = c.occupation !== null && c.occupation > 100;
              return (
                <button
                  type="button"
                  key={c.id}
                  onClick={() => {
                    setCentre(String(c.id));
                    document.getElementById("liste-des-lots")?.scrollIntoView({
                      behavior: "smooth",
                    });
                  }}
                  className="rounded-3xl border border-stone-100 bg-white p-5 text-left shadow-sm transition hover:-translate-y-1 hover:border-orange-200 hover:shadow-lg"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="font-extrabold text-stone-800">{c.nom}</h3>
                      <p className="mt-1 text-xs text-stone-400">
                        {c.lots.length} lot(s) enregistré(s)
                      </p>
                    </div>
                    <JaugeSante score={c.sante} />
                  </div>

                  <div className="mt-5 flex items-end justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold text-stone-400">Stock enregistré</p>
                      <p className="mt-1 text-xl font-extrabold text-stone-800">
                        {fmtNombre(c.quantite)}
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="text-xs font-semibold text-stone-400">Capacité</p>
                      <p className="mt-1 font-bold text-stone-700">
                        {c.capacite > 0 ? fmtNombre(c.capacite) : "Non définie"}
                      </p>
                    </div>
                  </div>

                  {c.occupation !== null ? (
                    <>
                      <div className="mb-2 mt-4 flex justify-between text-xs">
                        <span className="font-semibold text-stone-500">Occupation</span>
                        <span className={`font-extrabold ${depasse ? "text-rose-600" : "text-stone-700"}`}>
                          {Math.round(c.occupation)}%
                        </span>
                      </div>
                      <Barre
                        valeur={c.occupation}
                        couleur={depasse ? "bg-rose-500" : "bg-orange-500"}
                      />
                      {depasse && (
                        <p className="mt-2 flex items-center gap-1.5 text-xs font-bold text-rose-600">
                          <AlertTriangle size={13} />
                          Capacité dépassée de {fmtNombre(c.quantite - c.capacite)}
                        </p>
                      )}
                    </>
                  ) : (
                    <p className="mt-4 text-xs text-stone-400">
                      Capacité non renseignée : taux d'occupation indisponible.
                    </p>
                  )}

                  <div className="mt-4 flex items-center justify-between border-t border-stone-100 pt-3 text-xs">
                    <span className="text-stone-400">
                      {fmtNombre(c.qNonConforme)} non conforme(s) · {fmtNombre(c.qPerimee)} périmé(s)
                    </span>
                    <ChevronRight size={16} className="text-orange-700" />
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Péremption */}
      <section className="rounded-3xl border border-stone-100 bg-white p-6 shadow-sm">
        <SectionTitre
          titre="Calendrier des péremptions"
          description="Quantités dont la date de péremption arrive dans les 30 prochains jours"
        />

        <div className="mb-5 flex flex-wrap items-center gap-3">
          <div className="rounded-2xl bg-amber-50 px-4 py-3">
            <p className="text-xs font-bold uppercase tracking-wide text-amber-700">
              Quantité à risque
            </p>
            <p className="mt-1 text-2xl font-extrabold text-amber-800">
              {fmtNombre(d.quantiteExpirant)}
            </p>
          </div>
          <div className="rounded-2xl bg-stone-50 px-4 py-3">
            <p className="text-xs font-bold uppercase tracking-wide text-stone-500">
              Lots concernés
            </p>
            <p className="mt-1 text-2xl font-extrabold text-stone-800">
              {d.expirant.length}
            </p>
          </div>
        </div>

        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {d.prochainesSemaines.map((semaine, index) => {
            const max = Math.max(1, ...d.prochainesSemaines.map((s) => s.quantite));
            return (
              <div key={semaine.label} className="rounded-2xl bg-stone-50 p-4">
                <p className="text-xs font-bold text-stone-500">{semaine.label}</p>
                <p className="mt-2 text-xl font-extrabold text-stone-800">
                  {fmtNombre(semaine.quantite)}
                </p>
                <p className="mt-1 text-xs text-stone-400">
                  {semaine.nombre} lot(s)
                </p>
                <div className="mt-4 h-2 overflow-hidden rounded-full bg-stone-200">
                  <div
                    className={`h-full rounded-full transition-all duration-700 ${index === 0 ? "bg-rose-500" : "bg-orange-400"}`}
                    style={{ width: `${(semaine.quantite / max) * 100}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        {d.expirant.length > 0 && (
          <div className="mt-5 overflow-x-auto">
            <table className="w-full min-w-[600px] text-left text-sm">
              <thead>
                <tr className="border-b border-stone-100 text-xs uppercase tracking-wide text-stone-400">
                  <th className="px-3 py-3">Lot</th>
                  <th className="px-3 py-3">Ressource</th>
                  <th className="px-3 py-3">Centre</th>
                  <th className="px-3 py-3 text-right">Quantité</th>
                  <th className="px-3 py-3 text-right">Jours restants</th>
                </tr>
              </thead>
              <tbody>
                {[...d.expirant]
                  .sort((a, b) => joursAvantPeremption(a.date_peremption) - joursAvantPeremption(b.date_peremption))
                  .map((l) => (
                    <tr key={l.id} className="border-b border-stone-50 last:border-0">
                      <td className="px-3 py-3 font-bold text-stone-800">{l.id_lot}</td>
                      <td className="px-3 py-3 text-stone-600">{l.type_ressource}</td>
                      <td className="px-3 py-3 text-stone-600">{l.centre_nom}</td>
                      <td className="px-3 py-3 text-right font-semibold">{fmtNombre(l.quantite_totale_lot)}</td>
                      <td className="px-3 py-3 text-right font-bold text-amber-700">
                        J-{joursAvantPeremption(l.date_peremption)}
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}

        {d.expirant.length === 0 && (
          <p className="mt-5 rounded-2xl bg-emerald-50 p-4 text-sm text-emerald-700">
            <Check className="mr-2 inline" size={16} />
            Aucun lot n'arrive à péremption dans les 30 prochains jours.
          </p>
        )}
      </section>

      {/* Recommandations calculées */}
      <section className="rounded-3xl border border-orange-100 bg-orange-50/60 p-6">
        <SectionTitre
          titre="Pistes de rééquilibrage"
          description="Suggestions calculées à partir des capacités de stockage enregistrées"
        />

        {recommandations.length > 0 ? (
          <div className="space-y-3">
            {recommandations.map((r, index) => (
              <div key={`${r.source}-${r.destination}-${index}`} className="rounded-2xl border border-orange-100 bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-2 text-sm font-bold text-stone-700">
                    <span>{r.source}</span>
                    <ArrowRight size={16} className="text-orange-700" />
                    <span>{r.destination}</span>
                  </div>
                  <span className="rounded-full bg-orange-100 px-3 py-1 text-sm font-extrabold text-orange-800">
                    Jusqu'à {fmtNombre(r.quantite)} unité(s)
                  </span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-stone-500">
                  Calcul : minimum entre l'excédent du centre source ({fmtNombre(r.excedentInitial)}) et la capacité libre du centre destinataire ({fmtNombre(r.placeInitiale)}).
                </p>
                <p className="mt-1 text-xs text-stone-400">
                  Suggestion indicative : vérifier le type de ressource, les conditions de transport et les contraintes opérationnelles avant tout transfert.
                </p>
              </div>
            ))}
          </div>
        ) : (
          <div className="rounded-2xl bg-white p-5 text-sm text-stone-500">
            <Check className="mr-2 inline text-emerald-600" size={17} />
            Aucun transfert de capacité n'est suggéré avec les capacités actuellement renseignées.
            <p className="mt-2 text-xs text-stone-400">
              Cette vérification ne remplace pas l'analyse des seuils minimums par type de ressource.
            </p>
          </div>
        )}
      </section>

      {/* Alertes et incohérences */}
      <section className="grid gap-4 md:grid-cols-2">
        <Link
          to="/ressources/alertes"
          className="group rounded-3xl border border-rose-100 bg-white p-5 shadow-sm transition hover:-translate-y-1 hover:shadow-lg"
        >
          <div className="flex items-center justify-between">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-rose-50 text-rose-700">
              <CircleAlert size={22} />
            </span>
            <ChevronRight className="text-stone-300 transition group-hover:translate-x-1 group-hover:text-rose-600" />
          </div>
          <p className="mt-4 text-lg font-extrabold text-stone-800">Alertes de pénurie</p>
          <p className="mt-1 text-sm text-stone-500">
            Consulter les ressources sous les seuils de stock.
          </p>
          <p className="mt-3 text-2xl font-extrabold text-rose-700">
            {alertes.length}
            <span className="ml-2 text-xs font-semibold text-stone-400">alerte(s) détectée(s)</span>
          </p>
        </Link>

        <Link
          to="/ressources/incoherences"
          className="group rounded-3xl border border-amber-100 bg-white p-5 shadow-sm transition hover:-translate-y-1 hover:shadow-lg"
        >
          <div className="flex items-center justify-between">
            <span className="grid h-11 w-11 place-items-center rounded-2xl bg-amber-50 text-amber-700">
              <AlertTriangle size={22} />
            </span>
            <ChevronRight className="text-stone-300 transition group-hover:translate-x-1 group-hover:text-amber-600" />
          </div>
          <p className="mt-4 text-lg font-extrabold text-stone-800">Incohérences détectées</p>
          <p className="mt-1 text-sm text-stone-500">
            Examiner les anomalies de volume et de conformité.
          </p>
          <p className="mt-3 text-2xl font-extrabold text-amber-700">
            {incoherences.length}
            <span className="ml-2 text-xs font-semibold text-stone-400">anomalie(s) détectée(s)</span>
          </p>
        </Link>
      </section>

      {/* Explication des calculs */}
      <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm">
        <button
          type="button"
          onClick={() => setAfficherCalculs(!afficherCalculs)}
          aria-expanded={afficherCalculs}
          className="flex w-full items-center justify-between gap-4 p-5 text-left"
        >
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-xl bg-stone-100 text-stone-600">
              <Info size={20} />
            </span>
            <div>
              <p className="font-extrabold text-stone-800">Comment les indicateurs sont-ils calculés ?</p>
              <p className="mt-1 text-xs text-stone-400">
                Formules et limites des estimations
              </p>
            </div>
          </div>
          <ChevronRight
            size={20}
            className={`text-stone-400 transition ${afficherCalculs ? "rotate-90" : ""}`}
          />
        </button>

        {afficherCalculs && (
          <div className="grid gap-4 border-t border-stone-100 bg-stone-50/70 p-5 md:grid-cols-2">
            <div className="rounded-2xl bg-white p-4">
              <p className="font-bold text-stone-800">Score de santé</p>
              <p className="mt-2 text-sm leading-relaxed text-stone-600">
                100 − (part périmée × 40) − (part non conforme × 35) − (part expirant sous 30 jours × 25).
              </p>
              <p className="mt-2 text-xs text-stone-400">
                Les parts sont calculées sur la quantité totale du centre. Le score est limité entre 0 et 100. Il s'agit d'un indicateur interne, pas d'une norme officielle.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-4">
              <p className="font-bold text-stone-800">Occupation du centre</p>
              <p className="mt-2 text-sm leading-relaxed text-stone-600">
                Quantité totale enregistrée ÷ capacité de stockage × 100.
              </p>
              <p className="mt-2 text-xs text-stone-400">
                Si la capacité n'est pas renseignée ou vaut zéro, le taux n'est pas calculé.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-4">
              <p className="font-bold text-stone-800">Péremption à 30 jours</p>
              <p className="mt-2 text-sm leading-relaxed text-stone-600">
                Somme des quantités des lots dont la date de péremption se situe entre aujourd'hui et les 30 prochains jours.
              </p>
              <p className="mt-2 text-xs text-stone-400">
                Il s'agit d'une projection des dates de péremption, pas d'une prévision de consommation.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-4">
              <p className="font-bold text-stone-800">Pistes de rééquilibrage</p>
              <p className="mt-2 text-sm leading-relaxed text-stone-600">
                Quantité proposée = minimum entre le dépassement de capacité du centre source et la capacité libre du centre destinataire.
              </p>
              <p className="mt-2 text-xs text-stone-400">
                Cette suggestion porte sur la capacité globale. Elle ne vérifie pas les seuils par produit, la compatibilité des lots ou les coûts de transport.
              </p>
            </div>

            <div className="rounded-2xl bg-white p-4 md:col-span-2">
              <p className="font-bold text-stone-800">Valeur financière du stock</p>
              <p className="mt-2 text-sm text-stone-600">
                Somme de (quantité du lot × prix d'achat unitaire) pour les lots retournés par l'API.
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Liste des lots */}
      <section id="liste-des-lots" className="scroll-mt-6">
        <SectionTitre
          titre="Inventaire des lots"
          description="Consulter, filtrer, modifier ou supprimer les lots enregistrés"
          action={
            <Link
              to="/ressources/nouveau"
              className="inline-flex items-center gap-1.5 text-sm font-bold text-orange-700 hover:text-orange-900 print:hidden"
            >
              <Plus size={16} /> Nouveau lot
            </Link>
          }
        />

        <div className="mb-4 flex flex-wrap items-center justify-between gap-3 print:hidden">
          <div className="flex flex-wrap gap-2">
            {ETATS.map(([code, label]) => (
              <button
                key={code}
                onClick={() => setEtat(code)}
                className={`rounded-full px-4 py-2 text-xs font-bold transition ${
                  etat === code
                    ? "bg-orange-700 text-white"
                    : "bg-white text-stone-500 hover:bg-orange-50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Filtrer par centre"
              className="rounded-xl border border-stone-200 bg-white px-4 py-2.5 text-sm outline-none focus:border-orange-500"
              value={centre}
              onChange={(e) => setCentre(e.target.value)}
            >
              <option value="">Tous les centres</option>
              {centres.map((c) => (
                <option key={c.id} value={c.id}>{c.nom}</option>
              ))}
            </select>
            {centre && (
              <button
                onClick={() => setCentre("")}
                className="text-xs font-semibold text-orange-700 hover:underline"
              >
                Effacer le filtre
              </button>
            )}
          </div>
        </div>

        <div className="overflow-x-auto rounded-3xl border border-stone-100 bg-white shadow-sm">
          {lots.length === 0 ? (
            <div className="p-12 text-center">
              <Package className="mx-auto mb-3 text-stone-300" size={36} />
              <p className="font-bold text-stone-600">Aucun lot à afficher</p>
              <p className="mt-1 text-sm text-stone-400">
                Ajoutez un lot ou modifiez les filtres sélectionnés.
              </p>
              <Link
                to="/ressources/nouveau"
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-orange-700 px-4 py-2.5 text-sm font-bold text-white print:hidden"
              >
                <Plus size={16} /> Ajouter un lot
              </Link>
            </div>
          ) : (
            <table className="w-full min-w-[950px] text-left text-sm">
              <thead>
                <tr className="border-b border-stone-100 bg-stone-50/70 text-[11px] uppercase tracking-wider text-stone-400">
                  <th className="px-5 py-4 font-bold">Lot</th>
                  <th className="px-5 py-4 font-bold">Ressource</th>
                  <th className="px-5 py-4 font-bold">Centre</th>
                  <th className="px-5 py-4 text-right font-bold">Quantité</th>
                  <th className="px-5 py-4 text-right font-bold">Prix unitaire</th>
                  <th className="px-5 py-4 font-bold">Péremption</th>
                  <th className="px-5 py-4 font-bold">État</th>
                  <th className="px-5 py-4 text-right font-bold print:hidden">Actions</th>
                </tr>
              </thead>
              <tbody>
                {lots.map((l) => {
                  const jours = joursAvantPeremption(l.date_peremption);
                  const expireBientot = jours !== null && jours >= 0 && jours <= 30;

                  return (
                    <tr key={l.id} className="border-b border-stone-50 transition hover:bg-orange-50/30 last:border-0">
                      <td className="px-5 py-4">
                        <p className="font-extrabold text-stone-800">{l.id_lot}</p>
                      </td>
                      <td className="px-5 py-4 text-stone-600">{l.type_ressource}</td>
                      <td className="px-5 py-4 text-stone-600">{l.centre_nom}</td>
                      <td className="px-5 py-4 text-right font-bold text-stone-800">
                        {fmtNombre(l.quantite_totale_lot)}
                      </td>
                      <td className="px-5 py-4 text-right text-stone-600">
                        {fmtPrix(l.prix_achat_etat)}
                      </td>
                      <td className="px-5 py-4 text-stone-600">
                        <p>{fmtDate(l.date_peremption)}</p>
                        {expireBientot && (
                          <span className="mt-1 inline-flex items-center gap-1 rounded-full bg-amber-100 px-2.5 py-1 text-[10px] font-bold text-amber-800">
                            <Clock size={11} />
                            {jours === 0 ? "Aujourd'hui" : `Dans ${jours} jour(s)`}
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-4">
                        <span className={`rounded-full px-3 py-1 text-[11px] font-bold ${BADGES[l.etat] || "bg-stone-100 text-stone-600"}`}>
                          {l.etat_label || l.etat || "Inconnu"}
                        </span>
                      </td>
                      <td className="px-5 py-4 print:hidden">
                        <div className="flex justify-end gap-2">
                          <Link
                            to={`/ressources/${l.id}/modifier`}
                            className="inline-flex items-center gap-1 rounded-xl border border-stone-200 px-3 py-2 text-xs font-bold text-stone-600 hover:bg-stone-50"
                          >
                            <Pencil size={13} /> Modifier
                          </Link>
                          <button
                            onClick={() => setASupprimer(l)}
                            className="inline-flex items-center gap-1 rounded-xl bg-rose-50 px-3 py-2 text-xs font-bold text-rose-600 hover:bg-rose-100"
                          >
                            <Trash2 size={13} /> Supprimer
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>

      {/* Confirmation suppression */}
      {aSupprimer && (
        <div
          className="fixed inset-0 z-50 grid place-items-center bg-stone-950/50 p-4 backdrop-blur-sm print:hidden"
          onClick={() => !suppression && setASupprimer(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="titre-suppression"
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md rounded-3xl bg-white p-7 shadow-2xl"
          >
            <div className="grid h-12 w-12 place-items-center rounded-2xl bg-rose-50 text-rose-600">
              <Trash2 size={23} />
            </div>
            <h2 id="titre-suppression" className="mt-5 text-xl font-extrabold text-stone-800">
              Supprimer ce lot ?
            </h2>
            <p className="mt-2 text-sm text-stone-500">
              Le lot <strong className="text-stone-800">{aSupprimer.id_lot}</strong> sera supprimé définitivement.
            </p>

            <div className="mt-4 space-y-2 rounded-2xl bg-stone-50 p-4 text-sm text-stone-600">
              <p><strong>Ressource :</strong> {aSupprimer.type_ressource}</p>
              <p><strong>Centre :</strong> {aSupprimer.centre_nom}</p>
              <p><strong>Quantité :</strong> {fmtNombre(aSupprimer.quantite_totale_lot)}</p>
            </div>

            {aSupprimer.etat === "CONFORME" && (
              <p className="mt-3 flex items-start gap-2 rounded-xl bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle size={16} className="mt-0.5 shrink-0" />
                Ce lot est conforme et n'est pas périmé. Confirmez-vous sa suppression ?
              </p>
            )}

            <div className="mt-7 flex justify-end gap-3">
              <button
                autoFocus
                onClick={() => setASupprimer(null)}
                disabled={suppression}
                className="rounded-xl border border-stone-200 px-5 py-2.5 text-sm font-bold text-stone-600 hover:bg-stone-50 disabled:opacity-50"
              >
                Annuler
              </button>
              <button
                onClick={confirmerSuppression}
                disabled={suppression}
                className="rounded-xl bg-rose-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-rose-700 disabled:opacity-60"
              >
                {suppression ? "Suppression…" : "Supprimer"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Notification */}
      {succes && (
        <div
          role="status"
          className="fixed bottom-6 right-6 z-50 flex items-center gap-3 rounded-2xl border border-emerald-200 bg-white px-5 py-4 shadow-xl print:hidden"
        >
          <span className="grid h-9 w-9 place-items-center rounded-full bg-emerald-100 text-emerald-700">
            <Check size={18} />
          </span>
          <p className="text-sm font-bold text-stone-800">{succes}</p>
        </div>
      )}

      <style>{`
        @media print {
          @page { size: landscape; margin: 12mm; }
          body { background: white !important; color: #292524 !important; }
          body * { visibility: visible !important; }
          .print\\:hidden { display: none !important; }
          section, table, tr { break-inside: avoid; }
          #liste-des-lots { break-before: page; }
          button { box-shadow: none !important; }
        }
      `}</style>
    </div>
  );
}
