import { useEffect, useMemo, useRef } from "react";
import { ImagePlus, X } from "lucide-react";
import { MAX_MO, MAX_PHOTOS, verifierFichiers } from "../photos.js";

// Choix de photos (avec aperçus) : `fichiers` = File[] en attente d'envoi, `restant` = places libres.
export default function SelecteurPhotos({ fichiers, onChange, restant, onErreur }) {
  const entree = useRef(null);
  const apercus = useMemo(() => fichiers.map((f) => URL.createObjectURL(f)), [fichiers]);
  useEffect(() => () => apercus.forEach((u) => URL.revokeObjectURL(u)), [apercus]);

  const ajouter = (e) => {
    const { ok, erreur } = verifierFichiers([...e.target.files], MAX_PHOTOS - restant + fichiers.length);
    e.target.value = "";            // permet de re-choisir le même fichier
    onErreur?.(erreur);
    if (ok.length) onChange([...fichiers, ...ok]);
  };

  return (
    <div>
      <div className="flex flex-wrap gap-3">
        {fichiers.map((f, i) => (
          <div key={`${f.name}-${i}`} className="relative h-24 w-24 overflow-hidden rounded-xl border border-slate-200">
            <img src={apercus[i]} alt={f.name} className="h-full w-full object-cover" />
            <button type="button" aria-label={`Retirer ${f.name}`}
              onClick={() => onChange(fichiers.filter((_, j) => j !== i))}
              className="absolute right-1 top-1 grid h-6 w-6 place-items-center rounded-full bg-slate-900/70 text-white hover:bg-rose-600">
              <X size={14} />
            </button>
          </div>
        ))}
        {restant - fichiers.length > 0 && (
          <button type="button" onClick={() => entree.current?.click()}
            className="grid h-24 w-24 place-items-center rounded-xl border-2 border-dashed border-slate-300 text-slate-400 transition hover:border-emerald-500 hover:text-emerald-600">
            <span className="flex flex-col items-center gap-1 text-xs font-semibold"><ImagePlus size={22} /> Ajouter</span>
          </button>
        )}
      </div>
      <input ref={entree} type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple hidden onChange={ajouter} />
      <p className="mt-2 text-xs text-slate-400">
        Jusqu'à {MAX_PHOTOS} photos (JPEG, PNG, WEBP ou GIF, {MAX_MO} Mo maximum chacune).
      </p>
    </div>
  );
}
