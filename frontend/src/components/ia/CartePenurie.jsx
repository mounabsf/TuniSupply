import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { NIVEAUX_IA } from "../../iaConfig.js";

function Ajuster({ points }) {
  const map = useMap();
  const cle = JSON.stringify(points);
  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) map.setView(points[0], 9);
    else map.fitBounds(points, { padding: [40, 40], maxZoom: 9 });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cle, map]);
  return null;
}

// Un point par gouvernorat, placé à la moyenne des positions GPS réelles de ses commerces.
// Les gouvernorats sans coordonnée ne sont pas dessinés (aucune position inventée).
export default function CartePenurie({ gouvernorats, selection, onSelect, hauteur = 420 }) {
  const places = useMemo(() => gouvernorats.filter((g) => g.latitude !== null && g.longitude !== null), [gouvernorats]);
  const points = useMemo(() => places.map((g) => [g.latitude, g.longitude]), [places]);

  return (
    <MapContainer center={[34.0, 9.5]} zoom={6} scrollWheelZoom style={{ height: `${hauteur}px`, width: "100%" }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Ajuster points={points} />
      {places.map((g) => {
        const couleur = NIVEAUX_IA[g.niveau_regles]?.couleur || "#94a3b8";
        const actif = selection === g.gouvernorat;
        return (
          <CircleMarker key={g.gouvernorat} center={[g.latitude, g.longitude]}
            radius={actif ? 16 : 12 + Math.min(g.nb_produits_a_risque, 4) * 2}
            pathOptions={{ color: actif ? "#1e293b" : couleur, fillColor: couleur, fillOpacity: 0.75, weight: actif ? 3 : 2 }}
            eventHandlers={{ click: () => onSelect?.(g.gouvernorat) }}>
            <Popup>
              <b>{g.gouvernorat}</b><br />
              {g.niveau_regles ? `Risque ${NIVEAUX_IA[g.niveau_regles].label.toLowerCase()} (${g.score_regles}/100)` : "Aucun produit évalué"}<br />
              {g.nb_produits_a_risque} produit(s) à risque sur {g.nb_produits_evalues}<br />
              {g.nb_commerces} commerce(s)
            </Popup>
          </CircleMarker>
        );
      })}
    </MapContainer>
  );
}
