/* ================= REGROUPEMENT ================= */

function ApercuRegroupement() {
  const [data, setData] = useState(null);
  const [chargement, setChargement] = useState(true);
  const [erreur, setErreur] = useState("");

  useEffect(() => {
    api.get("/regroupement/?rayon_km=2&min_commerces=2")
      .then(setData)
      .catch(() => setErreur("Impossible de charger les regroupements."))
      .finally(() => setChargement(false));
  }, []);

  const tous = Array.isArray(data?.groupes) ? data.groupes : [];
  const groupes = tous.filter((g) => !g.isole);
  const isoles = tous.filter((g) => g.isole);

  return (
    <div className="space-y-5">

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-amber-100 bg-white p-5">
          <p className="text-sm text-slate-500">Groupes (rayon 2 km)</p>
          <p className="mt-2 text-3xl font-extrabold text-slate-800">{groupes.length}</p>
        </div>

        <div className="rounded-2xl border border-amber-100 bg-white p-5">
          <p className="text-sm text-slate-500">Commerces analysés</p>
          <p className="mt-2 text-3xl font-extrabold text-slate-800">{data?.nombre_commerces ?? 0}</p>
        </div>

        <div className="rounded-2xl border border-amber-100 bg-white p-5">
          <p className="text-sm text-slate-500">Commerces isolés</p>
          <p className="mt-2 text-3xl font-extrabold text-emerald-700">{isoles.length}</p>
        </div>
      </div>

      <section className="rounded-3xl border border-amber-100 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-slate-800">
              Demandes regroupées par proximité
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              Les commerces proches sont consolidés avec l'algorithme DBSCAN.
            </p>
          </div>
          <Link
            to="/demandes/regroupement"
            className="flex items-center gap-2 rounded-xl bg-[#75452f] px-4 py-3 text-sm font-semibold text-white hover:bg-[#603822]"
          >
            Voir les détails <Icons.ArrowRight size={16} />
          </Link>
        </div>

        {chargement && (
          <p className="py-8 text-center text-slate-400">Chargement...</p>
        )}

        {erreur && (
          <p className="mt-4 rounded-xl bg-rose-50 p-4 text-rose-700">{erreur}</p>
        )}

        {data?.message && (
          <p className="mt-4 rounded-xl bg-amber-50 p-4 text-sm text-amber-800">{data.message}</p>
        )}

        {!chargement && !erreur && !data?.message && groupes.length === 0 && (
          <p className="mt-5 rounded-xl bg-slate-50 p-6 text-center text-slate-500">
            Aucun groupe pour le moment.
          </p>
        )}

        <div className="mt-5 grid gap-4 md:grid-cols-2">
          {groupes.map((g, i) => (
            <div key={g.id} className="rounded-2xl border border-slate-100 p-5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-3">
                  <div className="rounded-xl bg-amber-50 p-3 text-amber-800">
                    <Icons.MapPin size={20} />
                  </div>
                  <div>
                    <h3 className="font-bold text-slate-800">Groupe {i + 1}</h3>
                    <p className="text-xs text-slate-400">{g.nombre_commerces} commerces proches</p>
                  </div>
                </div>
                <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
                  {g.nombre_demandes} demande(s)
                </span>
              </div>

              <div className="mt-4 space-y-2">
                {g.produits.map((p) => (
                  <div key={p.produit_id}
                    className="flex justify-between rounded-xl bg-[#faf7ef] px-3 py-3 text-sm">
                    <span className="font-medium text-slate-700">{p.produit_nom}</span>
                    <span className="font-bold text-[#75452f]">
                      {Number(p.quantite_totale).toLocaleString("fr-FR")}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}