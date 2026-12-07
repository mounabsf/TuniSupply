import { Check } from "lucide-react";

// Petit message de succès en bas à droite (le parent le fait disparaître au bout de 4 s).
export default function Toast({ message }) {
  if (!message) return null;
  return (
    <div
      role="status"
      className="fixed bottom-6 right-6 z-50 flex items-center gap-3 rounded-2xl border border-emerald-200 bg-white px-5 py-4 shadow-xl shadow-slate-200/60"
    >
      <span className="grid h-9 w-9 place-items-center rounded-full bg-emerald-100 text-emerald-700">
        <Check size={18} />
      </span>
      <p className="text-sm font-semibold text-slate-800">{message}</p>
    </div>
  );
}