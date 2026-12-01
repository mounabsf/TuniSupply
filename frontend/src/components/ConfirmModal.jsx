import { useEffect } from "react";
import { Trash2 } from "lucide-react";

// Fenêtre de confirmation aux couleurs du thème (remplace window.confirm).
// Échap ou un clic à côté la ferme.
export default function ConfirmModal({ titre, children, confirmer = "Supprimer", occupe = false, onConfirm, onCancel }) {
  useEffect(() => {
    const fermer = (e) => e.key === "Escape" && !occupe && onCancel();
    window.addEventListener("keydown", fermer);
    return () => window.removeEventListener("keydown", fermer);
  }, [occupe, onCancel]);

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-brand-dark/50 p-4 backdrop-blur-sm"
      onClick={() => !occupe && onCancel()}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titre-confirmation"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-3xl bg-white p-8 shadow-xl shadow-slate-200/60"
      >
        <div className="grid h-14 w-14 place-items-center rounded-2xl bg-rose-50 text-rose-600">
          <Trash2 size={26} />
        </div>
        <h2 id="titre-confirmation" className="mt-5 text-2xl font-extrabold text-slate-800">{titre}</h2>
        <div className="mt-2 text-slate-500">{children}</div>

        <div className="mt-8 flex justify-end gap-3">
          <button
            autoFocus
            onClick={onCancel}
            disabled={occupe}
            className="rounded-xl border border-slate-200 px-5 py-2.5 font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
          >
            Annuler
          </button>
          <button
            onClick={onConfirm}
            disabled={occupe}
            className="rounded-xl bg-rose-600 px-6 py-2.5 font-semibold text-white shadow-lg shadow-rose-600/30 hover:bg-rose-700 disabled:opacity-60"
          >
            {occupe ? "En cours…" : confirmer}
          </button>
        </div>
      </div>
    </div>
  );
}