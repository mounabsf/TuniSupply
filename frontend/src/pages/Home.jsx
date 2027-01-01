import { Link } from "react-router-dom";
import { ArrowRight, CircleCheck, ClipboardList, Hammer, Siren, TriangleAlert } from "lucide-react";
import imageHome from "../assets/brown_h.jpg";
import { Anneau, Barres, Courbes, Jauge, Nombre } from "../components/charts.jsx";
import Graphique from "../components/Graphique.jsx";
import { COULEURS } from "../couleurs.js";
import { visibleModules } from "../modules.js";
import { useAuth } from "../auth/context.js";
import { useDashboard } from "../hooks.js";
import { useEffect, useState } from "react";
import { api } from "../api.js";
const COULEUR_STATUT = {
  EN_ATTENTE: COULEURS.dore, ACCEPTEE: COULEURS.terracotta, LIVREE: COULEURS.olive,
  REFUSEE: COULEURS.brique, ANNULEE: COULEURS.sable,
};
const COULEUR_TYPE = {
  PRIX_ABUSIF: COULEURS.brique, STOCKAGE_EXCESSIF: COULEURS.dore,
  PRODUIT_PERIME: COULEURS.terracotta, AUTRE: COULEURS.sable,
};
const LIEN_DEMARRAGE = {
  ADMIN: { to: "/demandes", label: "Gérer les demandes" },
  COMMERCANT: { to: "/demandes", label: "Mes demandes" },
  GROSSISTE: { to: "/demandes", label: "Traiter les demandes" },
  LOGISTICIEN: { to: "/logistique", label: "Opérations logistiques" },
  INSPECTEUR: { to: "/anomalies", label: "Consulter les signalements" },
};

// Cartes de modules en « bento » : une rangée = un groupe, chaque carte prend la même part de la rangée.
// Les groupes de 2 cartes (contenu plus large : chiffres clés + graphique côte à côte) occupent la moitié.
const GROUPES = [
  ["demandes", "stocks", "anomalies"],
  ["ressources", "logistique", "comptes"],
  ["fournisseurs", "intelligence"],
];
const SPAN_LG = { 12: "lg:col-span-12", 6: "lg:col-span-6", 4: "lg:col-span-4" };

// Chiffres clés mis en avant sur les cartes alimentées par l'API (les autres passent en ligne secondaire).
// Ce sont des intitulés renvoyés par le backend ; si l'un manque, la carte prend les premiers disponibles.
const PRINCIPAUX = {
  fournisseurs: ["Fournisseurs", "Actifs", "Livraisons ponctuelles"],
  intelligence: ["Commerces géolocalisés", "Demandes à risque", "Analyses Gemini"],
};

// Cadre d'une carte : titre (+ icône du module), lien « Voir le détail », puis le contenu.
function Carte({ titre, module: m, droite, large = false, className = "", children }) {
  return (
    <section className={`accueil-apparition flex h-full min-w-0 flex-col rounded-3xl border border-black/5 bg-white p-5 shadow-sm shadow-slate-200/70 transition duration-200 hover:-translate-y-0.5 hover:shadow-lg motion-reduce:transform-none ${className}`}>
      <div className={`flex items-center justify-between gap-3 ${m ? "" : "flex-wrap gap-y-1"}`}>
        {m ? (
          <Link to={m.base} className="flex min-w-0 items-center gap-3 hover:opacity-80">
            <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br ${m.tone.grad} text-white`}><m.icon size={18} /></span>
            <h2 className="truncate text-base font-extrabold text-slate-800">{titre}</h2>
          </Link>
        ) : <h2 className="text-base font-extrabold text-slate-800">{titre}</h2>}
        {m ? (
          <Link to={m.base} aria-label={`Voir le détail : ${titre}`} title="Voir le détail"
            className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-bold text-[#75452f] hover:bg-amber-50">
            {large && <span className="hidden sm:inline">Voir le détail</span>} <ArrowRight size={16} />
          </Link>
        ) : droite}
      </div>
      <div className="mt-4 flex-1">{children}</div>
    </section>
  );
}

// Indicateur clé de la première rangée (valeurs issues de /api/dashboard/ → kpis)
function Kpi({ icone: Icone, titre, valeur, suffixe, detail, tone }) {
  return (
    <div className="accueil-apparition flex min-w-0 flex-col justify-between rounded-3xl border border-black/5 bg-white p-3.5 shadow-sm sm:p-4 shadow-slate-200/70 transition duration-200 hover:-translate-y-0.5 hover:shadow-lg motion-reduce:transform-none">
      <div className="flex items-center gap-2">
        <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-lg sm:h-8 sm:w-8 sm:rounded-xl ${tone}`}><Icone size={15} /></span>
        <p className="truncate text-[11px] font-bold uppercase tracking-normal text-slate-500 sm:text-xs sm:tracking-wide">{titre}</p>
      </div>
      <p className="mt-3 text-3xl font-extrabold leading-none text-slate-800"><Nombre valeur={valeur} suffixe={suffixe} /></p>
      <p className="mt-1.5 truncate text-xs text-slate-500" title={detail}>{detail}</p>
    </div>
  );
}

// Un graphique a-t-il quelque chose à montrer ? (jamais de graphique vide ni de chiffres inventés)
const aDesDonnees = (g) =>
  g.type === "courbe" ? g.series?.some((s) => s.data.some((v) => v > 0)) : g.items?.some((i) => i.value > 0);

// Carte alimentée par la section d'un module (API /api/dashboard/ → sections) :
// 3 chiffres clés, les autres en ligne secondaire, puis le graphique avec sa légende à côté.
function CarteSection({ m, section }) {
  const graphique = section.graphiques.find(aDesDonnees);
  const action = m.actions?.find((a) => a.to && /Ajouter|Nouv|Planifier/.test(a.label));
  const preferes = PRINCIPAUX[m.key] || [];
  const principaux = preferes.map((l) => section.kpis.find((k) => k.label === l)).filter(Boolean);
  for (const k of section.kpis) if (principaux.length < 3 && !principaux.includes(k)) principaux.push(k);
  const secondaires = section.kpis.filter((k) => !principaux.includes(k));
  return (
    <Carte titre={m.title} module={m} large>
      <dl className="grid grid-cols-1 gap-2 sm:grid-cols-3 sm:gap-3">
        {principaux.slice(0, 3).map((k) => (
          <div key={k.label} className="grid min-w-0 grid-cols-[1fr_auto] gap-x-3 rounded-2xl bg-[#faf6ec] px-3 py-2.5 sm:block">
            <dt className="col-start-1 row-start-1 truncate text-[11px] font-semibold text-slate-500" title={k.label}>{k.label}</dt>
            <dd className="col-start-2 row-span-2 row-start-1 self-center text-2xl font-extrabold leading-tight text-slate-800 sm:mt-0.5"><Nombre valeur={k.valeur} suffixe={k.suffixe} /></dd>
            {k.detail && <p className="col-start-1 row-start-2 line-clamp-3 text-[11px] leading-snug text-slate-400" title={k.detail}>{k.detail}</p>}
          </div>
        ))}
      </dl>
      {secondaires.length > 0 && (
        <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
          {secondaires.map((k) => (
            <span key={k.label} title={k.detail}>{k.label} <b className="ml-0.5 text-slate-700"><Nombre valeur={k.valeur} suffixe={k.suffixe} /></b></span>
          ))}
        </p>
      )}
      <div className="mt-4 border-t border-slate-100 pt-4">
        {graphique ? (
          <>
            <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-slate-400">{graphique.titre}</p>
            <Graphique g={graphique} compact />
          </>
        ) : (
          <div className="rounded-2xl border border-dashed border-slate-200 p-4 text-center text-sm text-slate-500">
            Aucune donnée à représenter pour le moment.
            {action && <Link to={action.to} className="mt-1.5 block font-semibold text-[#75452f] hover:underline">{action.label} →</Link>}
          </div>
        )}
      </div>
    </Carte>
  );
}

// Aperçu en pointillés d'un module pas encore livré (remplacé automatiquement par son vrai graphique)
function Attente({ m }) {
  return (
    <section className="flex h-full flex-col rounded-3xl border-2 border-dashed border-slate-200 p-5">
      <Link to={m.base} className="flex items-center gap-3 hover:opacity-80">
        <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br ${m.tone.grad} text-white opacity-50`}><m.icon size={18} /></span>
        <h2 className="text-base font-extrabold text-slate-400">{m.title}</h2>
      </Link>
      <svg viewBox="0 0 200 60" className="mt-5 h-20 w-full text-slate-200" preserveAspectRatio="none" aria-hidden="true">
        {[14, 30, 22, 44, 36, 50, 28].map((h, k) => <rect key={k} x={k * 28 + 4} y={60 - h} width="18" height={h} rx="4" fill="currentColor" />)}
      </svg>
      <p className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-amber-700"><Hammer size={12} /> En développement</p>
    </section>
  );
}

export default function Home() {
  const { user } = useAuth();
  const { d, erreur, charger } = useDashboard();
  const [produitsStock, setProduitsStock] = useState([]);
  const [erreurStock, setErreurStock] = useState("");
  useEffect(() => {
    let active = true;
    const chargerStock = user?.role === "ADMIN"
      ? api.get("/stock/products/").then((produits) => produits.map((produit) => ({
        name: produit.name,
        quantity: Number(produit.quantity),
        is_low_stock: produit.is_low_stock,
      })))
      : ["COMMERCANT", "INSPECTEUR"].includes(user?.role)
        ? api.get("/stocks/").then((stocks) => stocks.map((stock) => ({
          name: `${stock.commerce_nom} · ${stock.produit_nom}`,
          quantity: Number(stock.quantite),
          is_low_stock: stock.est_critique,
        })))
        : Promise.resolve([]);

    chargerStock
      .then((stocks) => {
        if (!active) return;
        setProduitsStock(stocks);
        setErreurStock("");
      })
      .catch(() => {
        if (active) setErreurStock("Impossible de charger les stocks.");
      });
    return () => { active = false; };
  }, [user?.role]);
  const [lots, setLots] = useState([]);
  const [operations, setOperations] = useState([]);

  // L'API peut renvoyer une liste directe ou { results: [...] } (pagination)
  useEffect(() => {
    const liste = (r) => (Array.isArray(r) ? r : r?.results ?? []);
    // un rôle sans accès reçoit 403 : le graphique concerné reste simplement vide
    api.get("/ressources/lots/").then((r) => setLots(liste(r))).catch(() => {});
    api.get("/operations/").then((r) => setOperations(liste(r))).catch(() => {});
  }, []);
  if (erreur && !d) {
    return (
      <div className="rounded-3xl bg-white p-10 text-center shadow-lg shadow-slate-200/60">
        <p className="font-bold text-slate-800">Impossible de charger le tableau de bord.</p>
        <button onClick={charger} className="mt-4 rounded-xl bg-emerald-600 px-5 py-2.5 font-semibold text-white hover:bg-emerald-700">Réessayer</button>
      </div>
    );
  }
  if (!d) {
    return (
      <div className="animate-pulse space-y-5">
        <div className="h-56 rounded-[2rem] bg-slate-100" />
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <div key={i} className="h-28 rounded-3xl bg-slate-100" />)}</div>
        <div className="grid gap-5 lg:grid-cols-3"><div className="h-72 rounded-3xl bg-slate-100 lg:col-span-2" /><div className="h-72 rounded-3xl bg-slate-100" /></div>
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="h-64 rounded-3xl bg-slate-100" />)}</div>
      </div>
    );
  }

  const dates = d.demandes_par_jour.map((j) => j.date);
  const k = d.kpis;
  const series = [
    { nom: "Demandes", data: d.demandes_par_jour.map((j) => j.n), couleur: COULEURS.terracotta },
    { nom: "Anomalies", data: d.anomalies_par_jour.map((j) => j.n), couleur: COULEURS.brique },
  ];
  const lienDemarrage = LIEN_DEMARRAGE[user?.role];

  // Le graphique de chaque module : ceux de l'app (demandes, anomalies, comptes) ou celui qu'un module
  // enregistre lui-même (premier graphique de sa section) ; sinon un aperçu « en développement ».
  const graphiqueDuModule = (m) => {
    if (m.key === "demandes")
      return (
        <Carte titre={m.title} module={m}>
          <Anneau compact legende="Demandes" centre="demandes"
            parts={d.demandes_par_statut.map((s) => ({ label: s.label, value: s.n, color: COULEUR_STATUT[s.code] }))} />
        </Carte>
      );
    if (m.key === "anomalies")
      return (
        <Carte titre={m.title} module={m}>
          <Barres compact items={d.anomalies_par_type.map((t) => ({ label: t.label, value: t.n, color: COULEUR_TYPE[t.code] }))} />
        </Carte>
      );
    if (m.key === "comptes")
      return d.comptes && (
        <Carte titre={m.title} module={m}>
          <Anneau compact legende="Utilisateurs" centre="actifs"
            parts={d.comptes.par_role.map((r, i) => ({ label: r.label, value: r.n, color: [COULEURS.brique, COULEURS.dore, COULEURS.olive, COULEURS.chocolat, COULEURS.sable][i] }))} />
        </Carte>
      );
    if (m.key === "stocks") {
      // les 5 produits les plus en stock
      const top = [...produitsStock].sort((a, b) => b.quantity - a.quantity).slice(0, 5);
          return (
        <Carte titre={m.title} module={m}>
          {erreurStock ? (
            <p role="alert" className="py-8 text-center text-sm text-rose-600">{erreurStock}</p>
          ) : top.length ? (
            <Barres compact items={top.map((p) => ({
              label: p.name,
              value: p.quantity,
              color: p.quantity === 0 ? COULEURS.brique : p.is_low_stock ? COULEURS.dore : COULEURS.olive,
            }))} />
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">Aucun produit en stock.</p>
          )}
        </Carte>
      );
    }
    if (m.key === "ressources") {
      // quantité totale par type de ressource (5 plus gros)
      const parType = {};
      lots.forEach((l) => {
        parType[l.type_ressource] = (parType[l.type_ressource] || 0) + Number(l.quantite_totale_lot || 0);
      });
      const top = Object.entries(parType).sort((a, b) => b[1] - a[1]).slice(0, 5);
      return (
        <Carte titre={m.title} module={m}>
          {top.length ? (
            <Barres compact items={top.map(([nom, q], i) => ({
              label: nom,
              value: Math.round(q),
              color: [COULEURS.terracotta, COULEURS.dore, COULEURS.olive, COULEURS.chocolat, COULEURS.sable][i],
            }))} />
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">Aucun lot en réserve.</p>
          )}
        </Carte>
      );
    }

    if (m.key === "logistique") {
      const STATUTS = [
        ["PLANIFIEE", "Planifiée", COULEURS.dore],
        ["EN_COURS", "En cours", COULEURS.terracotta],
        ["TERMINEE", "Terminée", COULEURS.olive],
        ["ANNULEE", "Annulée", COULEURS.sable],
      ];
      return (
        <Carte titre={m.title} module={m}>
          {operations.length ? (
            <Anneau compact legende="Opérations" centre="opérations"
              parts={STATUTS.map(([code, label, color]) => ({
                label, color,
                value: operations.filter((o) => o.statut_livraison === code).length,
              }))} />
          ) : (
            <p className="py-8 text-center text-sm text-slate-400">Aucune opération planifiée.</p>
          )}
        </Carte>
      );
    }
    const section = d.sections.find((s) => s.cle === m.key);
    if (section && (section.kpis.length || section.graphiques.length))
      return <CarteSection m={m} section={section} />;
    return <Attente m={m} />;
  };

  // Rangées « bento » : chaque groupe partage la largeur de la rangée à parts égales, donc des hauteurs
  // alignées. Un module absent (rôle, données) est simplement sauté et les autres s'élargissent.
  const visibles = visibleModules(user);
  const connues = GROUPES.flat();
  const groupes = [...GROUPES, visibles.filter((m) => !connues.includes(m.key)).map((m) => m.key)]
    .map((cles) => cles.map((cle) => visibles.find((m) => m.key === cle)).filter(Boolean)
      .map((m) => ({ m, carte: graphiqueDuModule(m) })).filter((x) => x.carte))
    .filter((g) => g.length);

  return (
    <div className="-mx-3 space-y-5 sm:mx-0 lg:space-y-6">
      {/* Bandeau d'accueil (d'origine) */}
      <section className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-teal-600 via-teal-700 to-brand-dark p-6 text-white shadow-2xl sm:p-10 lg:p-12">
        {/* Image d'arrière-plan */}
        <img src={imageHome} alt="Présentation TuniSupply" className="absolute inset-0 h-full w-full object-cover" />

        {/* Overlay pour garder le texte lisible */}
        <div className="absolute inset-0 bg-gradient-to-r from-emerald-950/80 via-emerald-900/60 to-transparent" />

        {/* Contenu */}
        <div className="relative max-w-2xl">
          <span className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-4 py-2 text-xs font-semibold text-white backdrop-blur-md">
            Plateforme nationale de distribution de proximité
          </span>

          <h1 className="mt-5 text-3xl font-extrabold leading-tight sm:text-4xl lg:text-5xl">
            Bienvenue sur TuniSupply AI
          </h1>

          <p className="mt-4 text-emerald-50">
            Accédez aux fonctionnalités de distribution correspondant à votre rôle.
          </p>

          {lienDemarrage && (
            <Link
              to={lienDemarrage.to}
              className="mt-6 inline-flex items-center gap-2 rounded-2xl bg-white px-6 py-3 font-bold text-emerald-700 shadow-lg transition hover:-translate-y-0.5 sm:mt-8"
            >
              Commencer <ArrowRight size={18} />
            </Link>
          )}
        </div>
      </section>

      {/* A. Indicateurs clés (API /dashboard/ → kpis) */}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:gap-5">
        <Kpi icone={ClipboardList} titre="Demandes" valeur={k.demandes} detail={`${k.en_attente} en attente`} tone="bg-amber-100 text-amber-700" />
        <Kpi icone={CircleCheck} titre="Traitement" valeur={k.taux_traitement} suffixe=" %" detail="des demandes traitées" tone="bg-emerald-100 text-emerald-700" />
        <Kpi icone={TriangleAlert} titre="Anomalies" valeur={k.anomalies} detail={`${k.anomalies_7j} sur 7 jours`} tone="bg-orange-100 text-orange-700" />
        <Kpi icone={Siren} titre="Alertes" valeur={k.alertes_urgentes} detail="urgentes (7 jours)" tone="bg-rose-100 text-rose-700" />
      </div>

      {/* B. Activité et pouls */}
      <div className="grid gap-4 lg:grid-cols-3 lg:gap-5">
        <div className="lg:col-span-2">
          <Carte titre="Activité sur 14 jours" droite={(
            <ul className="flex gap-3 text-xs text-slate-500">
              {series.map((s) => (
                <li key={s.nom} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full" style={{ background: s.couleur }} />{s.nom}</li>
              ))}
            </ul>
          )}>
            <div className="hidden sm:block"><Courbes dates={dates} series={series} hauteur={285} /></div>
            <div className="sm:hidden"><Courbes dates={dates} series={series} largeur={300} prefixe="airem" /></div>
          </Carte>
        </div>
        <Carte titre="Pouls de la distribution">
          <Jauge score={d.sante} clair compact />
          <dl className="mt-4 space-y-1.5 border-t border-slate-100 pt-3 text-sm">
            <div className="flex justify-between"><dt className="text-slate-500">Taux de traitement</dt><dd className="font-bold text-slate-800">{k.taux_traitement} %</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Demandes en attente</dt><dd className="font-bold text-slate-800">{k.en_attente}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">Alertes urgentes (7 j)</dt><dd className="font-bold text-slate-800">{k.alertes_urgentes}</dd></div>
          </dl>
        </Carte>
      </div>

      {/* C. Modules : grille bento, une rangée par groupe */}
      {groupes.map((groupe, gi) => {
        const n = groupe.length;
        const large = gi === 2;   // le groupe « chiffres clés + graphique » occupe la largeur en 1 colonne sur tablette
        return (
          <div key={gi} className="grid gap-4 md:grid-cols-2 lg:grid-cols-12 lg:gap-5">
            {groupe.map(({ m, carte }, i) => (
              <div key={m.key}
                className={`min-w-0 ${SPAN_LG[12 / n] ?? "lg:col-span-4"} ${large || (n % 2 === 1 && i === n - 1) ? "md:col-span-2" : ""}`}>
                {carte}
              </div>
            ))}
          </div>
        );
      })}
    </div>
  );
}
