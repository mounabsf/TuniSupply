import { useState } from "react";
import { MapContainer, TileLayer, CircleMarker, useMapEvents } from "react-leaflet";
import "leaflet/dist/leaflet.css";

function Clic({ onChange }) {
  useMapEvents({
    click: (e) => onChange(e.latlng.lat, e.latlng.lng),
  });
  return null;
}

export default function ChoisirPosition({ latitude, longitude, onChange }) {
  const aPosition = latitude && longitude;

  const utiliserGPS = () =>
    navigator.geolocation.getCurrentPosition(
      (pos) => onChange(pos.coords.latitude, pos.coords.longitude),
      () => alert("Impossible d'obtenir votre position.")
    );

  return (
    <div>
      <MapContainer
        center={aPosition ? [latitude, longitude] : [34.0, 9.5]}
        zoom={aPosition ? 13 : 6}
        style={{ height: "300px", borderRadius: "1rem" }}
      >
        <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <Clic onChange={onChange} />
        {aPosition && (
          <CircleMarker center={[latitude, longitude]} radius={10}
            pathOptions={{ color: "#fff", fillColor: "#16a34a", fillOpacity: 1 }} />
        )}
      </MapContainer>

      <button type="button" onClick={utiliserGPS}
        className="mt-3 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white">
        Utiliser ma position actuelle
      </button>
      {aPosition && (
        <p className="mt-2 text-xs text-slate-500">
          Lat : {Number(latitude).toFixed(6)} · Lng : {Number(longitude).toFixed(6)}
        </p>
      )}
    </div>
  );
}