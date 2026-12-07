const styles = {
  ACTIF: "bg-emerald-100 text-emerald-700",
  SUSPENDU: "bg-rose-100 text-rose-700",
  SOUS_SURVEILLANCE: "bg-amber-100 text-amber-700",
  INACTIF: "bg-slate-100 text-slate-500",
};

export default function StatutBadge({ statut }) {
  const labels = {
    ACTIF: "Actif",
    SUSPENDU: "Suspendu",
    SOUS_SURVEILLANCE: "Sous surveillance",
    INACTIF: "Inactif",
  };
  return (
    <span className={`rounded-full px-3 py-0.5 text-xs font-semibold ${styles[statut] || styles.INACTIF}`}>
      {labels[statut] || statut}
    </span>
  );
}
