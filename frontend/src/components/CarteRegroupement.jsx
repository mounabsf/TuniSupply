import { Fragment, useEffect, useMemo } from "react";
import {
  MapContainer, TileLayer, CircleMarker, Circle, Polyline, Popup, Tooltip, useMap,
} from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { couleurGroupe } from "./couleursGroupes.js";

const fmt = (n) => Number(n).toLocaleString("fr-FR");

/* Recadre la carte uniquement quand l'ensemble des points change (pas à chaque rendu) */
function Ajuster({ points, focus }) {
  const map = useMap();
  const cle = JSON.stringify(points);

  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) map.setView(points[0], 14);
    else map.fitBounds(points, { padding: [40, 40], maxZoom: 15 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle, map]);

  useEffect(() => {
    if (!focus || focus.length === 0) return;
    if (focus.length === 1) map.setView(focus[0], 15);
    else map.fitBounds(focus, { padding: [60, 60], maxZoom: 16 });
  }, [focus, map]);

  return null;
}

export default function CarteRegroupement({ groupes = [], tournee = null, focusId = null, hauteur = 480 }) {
  const points = useMemo(
    () => groupes.flatMap((g) => g.commerces.map((c) => [c.latitude, c.longitude])),
    [groupes],
  );

  const focus = useMemo(() => {
    const g = groupes.find((x) => x.id === focusId);
    return g ? g.commerces.map((c) => [c.latitude, c.longitude]) : null;
  }, [groupes, focusId]);

  return (
    <MapContainer center={[34.0, 9.5]} zoom={6} scrollWheelZoom
      style={{ height: `${hauteur}px`, width: "100%" }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Ajuster points={points} focus={focus} />

      {groupes.map((g) => {
        const couleur = couleurGroupe(g);
        const actif = focusId === g.id;
        return (
          <Fragment key={g.id}>
            {/* Zone réelle couverte par le groupe (+ 300 m de marge visuelle) */}
            {!g.isole && (
              <Circle
                center={[g.latitude_centre, g.longitude_centre]}
                radius={(g.etendue_km ?? 0) * 1000 + 300}
                pathOptions={{
                  color: couleur, fillColor: couleur,
                  fillOpacity: actif ? 0.18 : 0.08, weight: actif ? 3 : 2, dashArray: "6 6",
                }}
              />
            )}

            {g.commerces.map((c) => (
              <CircleMarker
                key={c.id}
                center={[c.latitude, c.longitude]}
                radius={g.isole ? 8 : 10}
                pathOptions={{ color: "#fff", weight: 2, fillColor: couleur, fillOpacity: 1 }}
              >
                <Tooltip direction="top" offset={[0, -8]}>
                  {g.isole ? c.nom : `Groupe ${g.numero} · ${c.nom}`}
                </Tooltip>
                <Popup>
                  <div style={{ minWidth: 180 }}>
                    <b>{c.nom}</b>
                    {c.adresse && <div style={{ color: "#64748b" }}>{c.adresse}</div>}
                    <div style={{ marginTop: 4, fontWeight: 600, color: couleur }}>
                      {g.isole
                        ? "Commerce isolé : livraison séparée"
                        : `Groupe ${g.numero} · ${g.nombre_commerces} commerces`}
                    </div>
                    <hr style={{ margin: "6px 0" }} />
                    <div style={{ fontSize: 12, color: "#64748b" }}>
                      {c.nombre_demandes} demande(s) en attente
                    </div>
                    {(c.produits || []).map((p) => (
                      <div key={p.produit_id} style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                        <span>{p.produit_nom}</span><b>{fmt(p.quantite_totale)}</b>
                      </div>
                    ))}
                  </div>
                </Popup>
              </CircleMarker>
            ))}
          </Fragment>
        );
      })}

      {/* Tournée planifiée : trajet + numéro de passage */}
      {tournee && tournee.ordre.length > 1 && (
        <Polyline
          positions={tournee.ordre.map((c) => [c.latitude, c.longitude])}
          pathOptions={{ color: "#3b2417", weight: 4, opacity: 0.85, dashArray: "10 8" }}
        />
      )}
      {tournee && tournee.ordre.map((c, i) => (
        <CircleMarker key={`etape-${c.id}`} center={[c.latitude, c.longitude]} radius={0}
          pathOptions={{ opacity: 0 }}>
          <Tooltip permanent direction="right" offset={[10, 0]}>
            <b>{i + 1}</b>
          </Tooltip>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
