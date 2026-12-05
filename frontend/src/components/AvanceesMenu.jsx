import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import * as Icons from "lucide-react";
import { api } from "../api.js";

/* Affiche un lien dans le menu pour CHAQUE avancée présente en base de données. */
export default function AvanceesMenu() {
  const [avancees, setAvancees] = useState([]);

  useEffect(() => {
    api.get("/avancees/").then(setAvancees).catch(() => setAvancees([]));
  }, []);

  if (avancees.length === 0) return null;

  return (
    <>
      {/* Copiez ici le style de votre titre de section ("DEMANDES D'ALLOCATION") */}
      <p className="mt-6 px-3 text-xs font-bold uppercase tracking-wide opacity-70">Avancées</p>

      {avancees.map((a) => {
        const Icone = Icons[a.icone] || Icons.Sparkles;
        return (
          <NavLink
            key={a.id}
            to={`/demandes/avancees/${a.slug}`}
            /* Remplacez ces classes par celles de vos autres liens du menu */
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-semibold transition ${
                isActive ? "bg-amber-50 text-emerald-800" : "hover:bg-white/10"
              }`
            }
          >
            <Icone size={18} />
            <span>{a.nom_menu}</span>
          </NavLink>
        );
      })}
    </>
  );
}