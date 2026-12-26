import { useCallback, useState } from "react";

export interface Coords {
  lat: number;
  lng: number;
}
export type GeoStatus = "idle" | "asking" | "ok" | "denied" | "unavailable";
const KEY = "resource.geo";

function saved(): Coords | null {
  try {
    const raw = sessionStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Coords) : null;
  } catch {
    return null;
  }
}

/** "Near me". Location stays in this tab (sessionStorage) and is only sent as search parameters. */
export function useGeolocation() {
  const [coords, setCoords] = useState<Coords | null>(saved);
  const [status, setStatus] = useState<GeoStatus>(saved() ? "ok" : "idle");

  const request = useCallback(() => {
    if (!("geolocation" in navigator)) {
      setStatus("unavailable");
      return;
    }
    setStatus("asking");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const c = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        sessionStorage.setItem(KEY, JSON.stringify(c));
        setCoords(c);
        setStatus("ok");
      },
      () => setStatus("denied"),
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 },
    );
  }, []);

  const clear = useCallback(() => {
    sessionStorage.removeItem(KEY);
    setCoords(null);
    setStatus("idle");
  }, []);

  return { coords, status, request, clear };
}
