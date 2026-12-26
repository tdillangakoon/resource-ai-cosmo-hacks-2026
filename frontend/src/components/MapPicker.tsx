import L from "leaflet";
import markerIcon2x from "leaflet/dist/images/marker-icon-2x.png";
import markerIcon from "leaflet/dist/images/marker-icon.png";
import markerShadow from "leaflet/dist/images/marker-shadow.png";
import { useEffect, useState } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { useTranslation } from "react-i18next";
import { roundCoord } from "../lib/format";
import { useGeolocation, type Coords } from "../lib/geo";
import { Button, Input } from "./ui";

// Bundlers break Leaflet's default icon paths, so point it at the imported files.
L.Icon.Default.mergeOptions({ iconUrl: markerIcon, iconRetinaUrl: markerIcon2x, shadowUrl: markerShadow });

export const DEFAULT_CENTER: Coords = { lat: 7.2906, lng: 80.6337 }; // Kandy

function Clicks({ onPick }: { onPick: (c: Coords) => void }) {
  useMapEvents({ click: (e) => onPick({ lat: roundCoord(e.latlng.lat), lng: roundCoord(e.latlng.lng) }) });
  return null;
}
function Recenter({ to }: { to: Coords | null }) {
  const map = useMap();
  useEffect(() => {
    if (to) map.setView([to.lat, to.lng], Math.max(map.getZoom(), 14));
  }, [to, map]);
  return null;
}

interface Props {
  value: Coords | null;
  onChange: (c: Coords | null) => void;
  height?: number;
}

/** Pick a point by clicking, dragging the pin, using GPS, or searching a place name (OpenStreetMap Nominatim). */
export function MapPicker({ value, onChange, height = 280 }: Props) {
  const { t } = useTranslation();
  const geo = useGeolocation();
  const [q, setQ] = useState("");
  const [searching, setSearching] = useState(false);
  const [note, setNote] = useState("");
  const [focus, setFocus] = useState<Coords | null>(null);

  const pick = (c: Coords) => {
    onChange({ lat: roundCoord(c.lat), lng: roundCoord(c.lng) });
    setFocus(c);
  };

  async function search() {
    if (!q.trim()) return;
    setSearching(true);
    setNote("");
    try {
      const url = `https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=lk&q=${encodeURIComponent(q)}`;
      const res = await fetch(url, { headers: { "accept-language": "en" } });
      const hits = (await res.json()) as { lat: string; lon: string }[];
      if (hits[0]) pick({ lat: Number(hits[0].lat), lng: Number(hits[0].lon) });
      else setNote(t("map.notFound"));
    } catch {
      setNote(t("map.searchFailed"));
    } finally {
      setSearching(false);
    }
  }

  const center = value ?? DEFAULT_CENTER;
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <Input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              void search();
            }
          }}
          placeholder={t("map.searchPlaceholder")}
          aria-label={t("map.searchPlaceholder")}
          className="min-w-0 flex-1"
        />
        <Button type="button" variant="secondary" loading={searching} onClick={() => void search()}>
          {t("map.search")}
        </Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => {
            geo.request();
          }}
          loading={geo.status === "asking"}
        >
          {t("map.useMyLocation")}
        </Button>
      </div>
      {geo.status === "ok" && geo.coords && !value && (
        <Button type="button" variant="ghost" size="sm" onClick={() => pick(geo.coords!)}>
          {t("map.useDetected")}
        </Button>
      )}
      {geo.status === "denied" && <p className="text-xs text-amber-700">{t("map.denied")}</p>}
      {note && <p className="text-xs text-amber-700">{note}</p>}
      <div className="overflow-hidden rounded-lg border border-slate-300" style={{ height }}>
        <MapContainer center={[center.lat, center.lng]} zoom={value ? 14 : 12} scrollWheelZoom={false} style={{ height: "100%", width: "100%" }}>
          <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
          <Clicks onPick={pick} />
          <Recenter to={focus} />
          {value && (
            <Marker
              position={[value.lat, value.lng]}
              draggable
              eventHandlers={{
                dragend: (e) => {
                  const p = (e.target as L.Marker).getLatLng();
                  onChange({ lat: roundCoord(p.lat), lng: roundCoord(p.lng) });
                },
              }}
            />
          )}
        </MapContainer>
      </div>
      <div className="flex items-center justify-between text-xs text-slate-500">
        <span>{value ? `${value.lat.toFixed(3)}, ${value.lng.toFixed(3)}` : t("map.clickToPlace")}</span>
        {value && (
          <button type="button" className="font-medium text-brand-800 hover:underline" onClick={() => onChange(null)}>
            {t("map.clear")}
          </button>
        )}
      </div>
    </div>
  );
}
