import { Component, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as Icons from "lucide-react";
import { api } from "../api.js";
import CarteRegroupement from "../components/CarteRegroupement.jsx";
import { couleurGroupe } from "../components/couleursGroupes.js";

const fmt = (n) => Number(n).toLocaleString("fr-FR");

/* Ton selon le score : vert = conforme, ambre = à vérifier, rouge = très élevé */
const TONS = {
  ok: { hex: "#16a34a", fond: "bg-emerald-50", texte: "text-emerald-800", barre: "bg-emerald-500", Icone: Icons.CheckCircle2 },
  alerte: { hex: "#d97706", fond: "bg-amber-50", texte: "text-amber-800", barre: "bg-amber-500", Icone: Icons.AlertTriangle },
  danger: { hex: "#e11d48", fond: "bg-rose-50", texte: "text-rose-800", barre: "bg-rose-500", Icone: Icons.ShieldAlert },
};

function calculerScore(quantite, plafond) {
  if (plafond <= 0 || quantite < 0) return null;
  if (quantite <= plafond) return 100;
  return Math.max(0, 100 * (2 - quantite / plafond));
}

class Garde extends Component {
  state = { erreur: null };
  static getDerivedStateFromError(erreur) {
    return { erreur };
  }
  render() {
    if (this.state.erreur) {
      return (
        <p className="rounded-2xl bg-rose-50 p-5 text-rose-700">
          Erreur d'affichage : {String(this.state.erreur.message)}
        </p>
      );
    }
    return this.props.children;
  }
}

/* Jauge circulaire */
function Jauge({ score, couleur }) {
  const R = 54;
  const C = 2 * Math.PI * R;
  const v = score ?? 0;
  return (
    <div className="relative h-40 w-40 shrink-0">
      <svg viewBox="0 0 140 140" className="h-full w-full -rotate-90">
        <circle cx="70" cy="70" r={R} fill="none" stroke="#efe4d3" strokeWidth="12" />
        <circle cx="70" cy="70" r={R} fill="none" stroke={couleur} strokeWidth="12" strokeLinecap="round"
          strokeDasharray={C} strokeDashoffset={C - (C * v) / 100}
          style={{ transition: "stroke-dashoffset .6s ease, stroke .3s" }} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">
        <div>
          <p className="text-4xl font-extrabold text-[#3b2417]">{score === null ? "—" : Math.round(score)}<span className="text-lg">{score === null ? "" : "%"}</span></p>
          <p className="text-xs font-medium text-[#8a6a52]">conformité</p>
        </div>
      </div>
    </div>
  );
}

/* ================= LEGITIMITE ================= */

function SimulateurLegitimite() {
  const [produits, setProduits] = useState([]);
  const [produitId, setProduitId] = useState("");
  const [quantite, setQuantite] = useState("0");
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    api.get("/produits/")
      .then((data) => {
        const liste = Array.isArray(data) ? data : data?.results || [];
        setProduits(liste);
        if (liste.length) setProduitId(String(liste[0].id));
      })
      .catch(() => setErreur("Impossible de charger les produits."))
      .finally(() => setChargement(false));
  }, []);

  const produit = produits.find((p) => String(p.id) === String(produitId));
  const plafond = Number(produit?.plafond_ministere);
  const qte = Number(quantite);
  const plafondValide =
    produit?.plafond_ministere !== null && produit?.plafond_ministere !== undefined &&
    Number.isFinite(plafond) && plafond > 0;
  const saisieValide = quantite !== "" && Number.isFinite(qte) && qte >= 0;

  const score = plafondValide && saisieValide ? calculerScore(qte, plafond) : null;
  const depassement = score === null ? 0 : Math.max(0, qte - plafond);
  const conforme = score !== null && qte <= plafond;
  const ton = score === null ? TONS.alerte : conforme ? TONS.ok : score >= 50 ? TONS.alerte : TONS.danger;

  const pas = plafondValide ? Math.max(1, Math.round(plafond / 10)) : 1;
  const ajuster = (d) => setQuantite(String(Math.max(0, (saisieValide ? qte : 0) + d)));

  const echelle = plafondValide ? Math.max(qte, plafond) * 1.15 : 1;
  const pctQte = plafondValide && saisieValide ? Math.min(100, (qte / echelle) * 100) : 0;
  const pctPlafond = plafondValide ? (plafond / echelle) * 100 : 0;

  if (chargement) return <p className="p-6 text-[#8a6a52]">Chargement des produits...</p>;

  const champ =
    "w-full rounded-2xl border border-[#e9d5b8] bg-white px-4 py-3 text-[#3b2417] outline-none transition focus:border-[#75452f] focus:ring-4 focus:ring-[#75452f]/10";

  return (
    <div className="grid gap-5 lg:grid-cols-5">
      {erreur && <p className="rounded-xl bg-rose-50 p-4 text-rose-700 lg:col-span-5">{erreur}</p>}

      {/* Saisie */}
      <section className="rounded-[2rem] bg-white p-6 shadow-sm ring-1 ring-[#e9d5b8] lg:col-span-2">
        <h2 className="flex items-center gap-2 font-bold text-[#3b2417]">
          <Icons.SlidersHorizontal size={18} className="text-[#75452f]" /> Votre demande
        </h2>

        <label className="mt-5 block text-sm font-semibold text-[#5b3622]">
          Produit
          <select value={produitId} onChange={(e) => setProduitId(e.target.value)} className={`${champ} mt-2`}>
            {produits.map((p) => <option key={p.id} value={p.id}>{p.nom}</option>)}
          </select>
        </label>

        <p className="mt-4 flex items-center justify-between rounded-2xl bg-[#f6ecdd] px-4 py-3 text-sm">
          <span className="text-[#8a6a52]">Plafond officiel</span>
          <b className="text-lg text-[#3b2417]">{plafondValide ? fmt(plafond) : "—"}</b>
        </p>

        <label className="mt-4 block text-sm font-semibold text-[#5b3622]">
          Quantité demandée
          <div className="mt-2 flex items-center gap-2">
            <button type="button" onClick={() => ajuster(-pas)} aria-label="Diminuer"
              className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[#f6ecdd] text-[#75452f] transition hover:bg-[#e9d5b8]">
              <Icons.Minus size={18} />
            </button>
            <input type="number" min="0" step="0.01" value={quantite} onChange={(e) => setQuantite(e.target.value)}
              className={`${champ} text-center text-xl font-extrabold`} />
            <button type="button" onClick={() => ajuster(pas)} aria-label="Augmenter"
              className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[#75452f] text-white transition hover:bg-[#603822]">
              <Icons.Plus size={18} />
            </button>
          </div>
        </label>

        {plafondValide && (
          <div className="mt-3 flex flex-wrap gap-2">
            {[0.5, 1, 1.5].map((f) => (
              <button key={f} type="button" onClick={() => setQuantite(String(Math.round(plafond * f)))}
                className="rounded-full bg-[#f6ecdd] px-3 py-1.5 text-xs font-bold text-[#5b3622] transition hover:bg-[#e9d5b8]">
                {f === 1 ? "= plafond" : `${f * 100}% du plafond`}
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Résultat : verdict en premier */}
      <section className="space-y-4 lg:col-span-3">
        <div className={`flex flex-wrap items-center gap-6 rounded-[2rem] p-6 ring-1 ring-black/5 ${ton.fond}`}>
          <Jauge score={score} couleur={ton.hex} />
          <div className="min-w-[200px] flex-1">
            <span className={`inline-flex items-center gap-2 text-xl font-extrabold ${ton.texte}`}>
              <ton.Icone size={24} />
              {score === null ? "Données insuffisantes" : conforme ? "Conforme au plafond" : "Vérification nécessaire"}
            </span>
            <p className={`mt-2 text-sm ${ton.texte} opacity-80`}>
              {score === null
                ? produit && !plafondValide
                  ? "Aucun plafond officiel valide n'est configuré pour ce produit."
                  : "Saisissez une quantité valide pour lancer le calcul."
                : conforme
                  ? "La quantité respecte le plafond du ministère. Aucune action requise."
                  : `La demande dépasse le plafond de ${fmt(depassement)}. Elle doit être examinée par une personne.`}
            </p>
          </div>
        </div>

        {score !== null && (
          <div className="rounded-[2rem] bg-white p-6 shadow-sm ring-1 ring-[#e9d5b8]">
            <div className="grid grid-cols-3 gap-3 text-center">
              {[
                ["Demandé", fmt(qte), "text-[#3b2417]"],
                ["Plafond", fmt(plafond), "text-[#3b2417]"],
                ["Dépassement", fmt(depassement), depassement > 0 ? "text-rose-600" : "text-emerald-600"],
              ].map(([l, v, c]) => (
                <div key={l} className="rounded-2xl bg-[#f6ecdd]/70 py-3">
                  <p className={`text-2xl font-extrabold ${c}`}>{v}</p>
                  <p className="text-xs font-medium text-[#8a6a52]">{l}</p>
                </div>
              ))}
            </div>

            <div className="relative mt-7 h-3 rounded-full bg-[#efe4d3]">
              <div className={`h-full rounded-full transition-all duration-500 ${ton.barre}`} style={{ width: `${pctQte}%` }} />
              <div className="absolute -top-2 h-7 w-0.5 bg-[#3b2417]" style={{ left: `${pctPlafond}%` }}>
                <span className="absolute -top-5 -translate-x-1/2 whitespace-nowrap text-[11px] font-bold text-[#3b2417]">plafond</span>
              </div>
            </div>
          </div>
        )}

        <p className="px-2 text-xs text-[#8a6a52]">
          Simulation indicative : le résultat ne constitue pas une décision automatique.
        </p>
      </section>
    </div>
  );
}

/* ================= REGROUPEMENT ================= */

function ProduitsGroupe({ produits, clair }) {
  const max = Math.max(...produits.map((p) => Number(p.quantite_totale)), 1);
  return (
    <ul className="space-y-3">
      {produits.map((p) => (
        <li key={p.produit_id}>
          <div className="flex justify-between text-sm">
            <span className={clair ? "text-white/90" : "font-medium text-[#3b2417]"}>
              {p.produit_nom}
              <span className="ml-1.5 text-[11px] opacity-60">· {p.nombre_demandes} demande(s)</span>
            </span>
            <b className={clair ? "text-white" : "text-[#75452f]"}>{fmt(p.quantite_totale)}</b>
          </div>
          <div className={`mt-1.5 h-1.5 rounded-full ${clair ? "bg-white/15" : "bg-[#efe4d3]"}`}>
            <div className={`h-full rounded-full ${clair ? "bg-amber-300" : "bg-[#75452f]"}`}
              style={{ width: `${(Number(p.quantite_totale) / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function ApercuRegroupement() {
  const [data, setData] = useState(null);
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    api.get("/regroupement/?rayon_km=2&min_commerces=2")
      .then(setData)
      .catch((e) => setErreur(e.erreur || "Impossible de charger les regroupements."))
      .finally(() => setChargement(false));
  }, []);

  const tous = Array.isArray(data?.groupes) ? data.groupes : [];
  const isoles = tous.filter((g) => g.isole);
  // déjà classés par priorité par le backend
  const groupes = tous.filter((g) => !g.isole);
  const sansPosition = data?.commerces_sans_position || [];
  const [premier, ...autres] = groupes;

  if (chargement) return <p className="p-6 text-[#8a6a52]">Chargement...</p>;

  return (
    <div className="space-y-5">
      {erreur && <p className="rounded-xl bg-rose-50 p-4 text-rose-700">{erreur}</p>}
      {data?.message && <p className="rounded-xl bg-amber-50 p-4 text-sm text-amber-800">{data.message}</p>}

      {/* Résumé en une ligne + accès à la carte */}
      <div className="flex flex-wrap items-center gap-3 rounded-[2rem] bg-white p-4 shadow-sm ring-1 ring-[#e9d5b8]">
        {[
          [groupes.length, "groupes", "bg-[#75452f] text-white"],
          [data?.nombre_commerces ?? 0, "commerces analysés", "bg-[#f6ecdd] text-[#3b2417]"],
          [isoles.length, "isolés", "bg-[#f6ecdd] text-[#b4541f]"],
        ].map(([v, l, c]) => (
          <span key={l} className={`inline-flex items-baseline gap-2 rounded-2xl px-4 py-2.5 ${c}`}>
            <b className="text-2xl font-extrabold">{v}</b>
            <span className="text-xs font-semibold opacity-80">{l}</span>
          </span>
        ))}
        <Link to="/regroupement"
          className="ml-auto inline-flex items-center gap-2 rounded-2xl bg-[#3b2417] px-5 py-3 text-sm font-bold text-white transition hover:bg-[#75452f]">
          <Icons.Map size={16} /> Voir la carte
        </Link>
      </div>

      {sansPosition.length > 0 && (
        <p className="flex flex-wrap items-center gap-2 rounded-xl bg-amber-50 p-4 text-sm text-amber-800">
          <Icons.MapPinOff size={16} />
          {sansPosition.length} commerce(s) sans position GPS ne sont pas pris en compte :{" "}
          {sansPosition.map((c) => c.nom).join(", ")}.
          <Link to="/regroupement" className="font-bold underline">Les localiser</Link>
        </p>
      )}

      {tous.length > 0 && (
        <div className="overflow-hidden rounded-[2rem] shadow-sm ring-1 ring-[#e9d5b8]">
          <CarteRegroupement groupes={tous} hauteur={320} />
        </div>
      )}

      {!erreur && !data?.message && groupes.length === 0 && (
        <p className="rounded-[2rem] bg-white p-10 text-center text-[#8a6a52]">
          Aucun groupe pour le moment. Les demandes en attente apparaîtront ici dès que des commerces seront voisins.
        </p>
      )}

      {/* Priorité n°1 */}
      {premier && (
        <section className="rounded-[2rem] bg-gradient-to-br from-[#4a2b1b] to-[#75452f] p-6 text-white shadow-xl shadow-[#75452f]/25 sm:p-8">
          <div className="grid gap-8 md:grid-cols-5">
            <div className="md:col-span-3">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-xs font-bold">
                <Icons.Flame size={14} className="text-amber-300" /> À livrer en premier
              </span>
              <h3 className="mt-4 flex items-center gap-3 text-2xl font-extrabold">
                <span className="h-3.5 w-3.5 rounded-full ring-2 ring-white" style={{ background: couleurGroupe(premier) }} />
                Groupe {premier.numero}
              </h3>
              <p className="mt-1 text-sm text-white/70">
                {premier.nombre_demandes} demande(s) dans {premier.nombre_commerces} commerces voisins : une seule tournée.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {(premier.commerces || []).map((c) => (
                  <span key={c.id} className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1.5 text-xs font-semibold">
                    <Icons.Store size={12} /> {c.nom}
                  </span>
                ))}
              </div>
            </div>
            <div className="rounded-2xl bg-black/15 p-5 md:col-span-2">
              <p className="mb-4 text-xs font-semibold text-white/60">Quantités à préparer</p>
              <ProduitsGroupe produits={premier.produits} clair />
            </div>
          </div>
        </section>
      )}

      {/* Les autres, par ordre de priorité */}
      {autres.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">
          {autres.map((g) => (
            <article key={g.id} className="rounded-[2rem] bg-white p-5 shadow-sm ring-1 ring-[#e9d5b8]">
              <div className="flex items-center gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl font-extrabold text-white"
                  style={{ background: couleurGroupe(g) }}>{g.numero}</span>
                <div className="flex-1">
                  <h3 className="font-bold text-[#3b2417]">Groupe {g.numero}</h3>
                  <p className="text-xs text-[#8a6a52]">{g.nombre_commerces} commerces proches</p>
                </div>
                <span className="rounded-full bg-amber-50 px-3 py-1 text-xs font-bold text-amber-800">
                  {g.nombre_demandes} demande(s)
                </span>
              </div>
              <div className="mt-4"><ProduitsGroupe produits={g.produits} /></div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

/* ================= PAGE PRINCIPALE ================= */

const COMPOSANTS = {
  LEGITIMITE: SimulateurLegitimite,
  REGROUPEMENT: ApercuRegroupement,
};

export default function AvanceeDetail() {
  const { slug } = useParams();
  // résultat associé au slug demandé : changer de page n'affiche jamais l'ancienne
  const [resultat, setResultat] = useState({ slug: null, avancee: null, erreur: "" });

  useEffect(() => {
    let annule = false;
    api.get(`/avancees/${slug}/`)
      .then((a) => { if (!annule) setResultat({ slug, avancee: a, erreur: "" }); })
      .catch(() => { if (!annule) setResultat({ slug, avancee: null, erreur: "Cette fonctionnalité est introuvable." }); });
    return () => { annule = true; };
  }, [slug]);

  const avancee = resultat.slug === slug ? resultat.avancee : null;
  const erreur = resultat.slug === slug ? resultat.erreur : "";

  if (erreur) return <div className="rounded-2xl bg-rose-50 p-5 text-rose-700">{erreur}</div>;
  if (!avancee) return <p className="p-6 text-[#8a6a52]">Chargement...</p>;

  const Icone = Icons[avancee.icone] || Icons.Sparkles;
  const Extra = COMPOSANTS[avancee.composant];
  const active = avancee.statut === "ACTIVE";

  return (
    <div className="space-y-6">
      {/* Bandeau : titre, état et objectif au même endroit */}
      <header className="rounded-[2rem] bg-gradient-to-br from-[#4a2b1b] via-[#5c3622] to-[#75452f] p-6 text-white shadow-xl shadow-[#75452f]/20 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-white/15 backdrop-blur">
              <Icone size={26} />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold sm:text-3xl">{avancee.titre}</h1>
              <p className="mt-1 max-w-2xl text-sm text-white/70">{avancee.description}</p>
            </div>
          </div>
          <span className={`inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-xs font-bold ${active ? "bg-emerald-400/20 text-emerald-200" : "bg-amber-300/20 text-amber-200"}`}>
            <span className={`h-2 w-2 rounded-full ${active ? "bg-emerald-300" : "bg-amber-300"}`} />
            {active ? "Fonction active" : "Fonction proposée"}
          </span>
        </div>
        <p className="mt-5 flex items-start gap-2.5 rounded-2xl bg-black/15 p-4 text-sm leading-6 text-white/85">
          <Icons.Lightbulb size={18} className="mt-0.5 shrink-0 text-amber-300" />
          {avancee.objectif}
        </p>
      </header>

      {Extra ? (
        <Garde><Extra /></Garde>
      ) : (
        <div className="rounded-2xl bg-white p-6 text-[#8a6a52]">
          Cette fonctionnalité ne dispose pas encore d'un module interactif.
        </div>
      )}
    </div>
  );
}