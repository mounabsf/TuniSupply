import { useEffect } from "react";
import { MapContainer, TileLayer, CircleMarker, Circle, Popup, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";

export const COULEURS = ["#16a34a", "#2563eb", "#dc2626", "#9333ea", "#ea580c", "#0891b2", "#ca8a04"];

/* Ajuste automatiquement le zoom pour voir tous les commerces */
function Ajuster({ points }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 0) return;
    map.fitBounds(points, { padding: [40, 40], maxZoom: 13 });
  }, [points, map]);
  return null;
}

export default function CarteRegroupement({ groupes = [], rayonKm = 2 }) {
  const points = groupes.flatMap((g) =>
    g.commerces.map((c) => [c.latitude, c.longitude])
  );

  let indexGroupe = 0;

  return (
    <MapContainer
      center={[34.0, 9.5]}
      zoom={6}
      style={{ height: "480px", width: "100%" }}
    >
      <TileLayer
        attribution="&copy; OpenStreetMap"
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Ajuster points={points} />

      {groupes.map((g) => {
        const couleur = g.isole ? "#94a3b8" : COULEURS[indexGroupe++ % COULEURS.length];

        return (
          <div key={g.id}>
            {!g.isole && (
              <Circle
                center={[g.latitude_centre, g.longitude_centre]}
                radius={rayonKm * 1000}
                pathOptions={{ color: couleur, fillColor: couleur, fillOpacity: 0.08 }}
              />
            )}

            {g.commerces.map((c) => (
              <CircleMarker
                key={c.id}
                center={[c.latitude, c.longitude]}
                radius={9}
                pathOptions={{ color: "#fff", weight: 2, fillColor: couleur, fillOpacity: 1 }}
              >
                <Popup>
                  <b>{c.nom}</b><br />
                  {c.adresse}<br />
                  {g.isole ? "Commerce isolé" : `${g.nombre_commerces} commerces dans ce groupe`}
                  <hr />
                  {g.produits.map((p) => (
                    <div key={p.produit_id}>
                      {p.produit_nom} : {Number(p.quantite_totale)}
                    </div>
                  ))}
                </Popup>
              </CircleMarker>
            ))}
          </div>
        );
      })}
    </MapContainer>
  );
}