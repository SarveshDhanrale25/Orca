"use client";
import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Language, MapLayer } from "@/lib/api";
import LayerToggle from "./LayerToggle";
import PFZLayer from "./PFZLayer";
import RouteLayer from "./RouteLayer";
import GeofenceLayer from "./GeofenceLayer";

// C3: the demo style is remote; when it fails to load (e.g. offline demo), use
// this plain local background so the canvas, markers and layer overlays stay
// visible. It declares no sources and no third-party map data.
const FALLBACK_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {},
  layers: [
    {
      id: "local-background",
      type: "background",
      paint: { "background-color": "#e8f1f5" },
    },
  ],
};
const REMOTE_STYLE_URL = "https://demotiles.maplibre.org/style.json";
// Bound a hung remote style request so an offline demo falls back promptly.
const REMOTE_STYLE_TIMEOUT_MS = 4000;

export default function MapView({
  point,
  layers = [],
  language = "en",
}: {
  point?: { lat: number; lon: number };
  layers?: MapLayer[];
  language?: Language;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map>();
  const marker = useRef<maplibregl.Marker>();
  const [visible, setVisible] = useState<Record<string, boolean>>({});
  const [fallback, setFallback] = useState(false);

  useEffect(() => {
    setFallback(false);
    const mapInstance = new maplibregl.Map({
      container: el.current!,
      style: REMOTE_STYLE_URL,
      center: [72.8, 19.0],
      zoom: 5,
    });
    map.current = mapInstance;
    let styleLoaded = false;
    let fallbackApplied = false;
    const applyFallback = () => {
      if (styleLoaded || fallbackApplied) return;
      fallbackApplied = true;
      mapInstance.setStyle(FALLBACK_STYLE, { diff: false });
      setFallback(true);
    };
    const timer = window.setTimeout(applyFallback, REMOTE_STYLE_TIMEOUT_MS);
    mapInstance.on("style.load", () => {
      styleLoaded = true;
      window.clearTimeout(timer);
    });
    mapInstance.on("error", applyFallback);
    return () => {
      window.clearTimeout(timer);
      mapInstance.remove();
    };
  }, []);

  useEffect(() => {
    if (!point || !map.current) return;
    marker.current?.remove();
    marker.current = new maplibregl.Marker().setLngLat([point.lon, point.lat]).addTo(map.current);
    map.current.flyTo({ center: [point.lon, point.lat], zoom: 8 });
  }, [point]);

  const overlays = layers.filter((l) =>
    ["pfz", "route", "geofence"].includes(l.type),
  );

  function isVisible(id: string) {
    return visible[id] !== false;
  }

  function toggle(id: string, next: boolean) {
    setVisible((v) => ({ ...v, [id]: next }));
  }

  // h-screen + sticky keeps the map pane and its overlays in the viewport
  // while the chat column scrolls (C3 offline visibility check).
  return (
    <div
      className="relative h-screen w-full md:sticky md:top-0"
      data-map-fallback={fallback ? "true" : "false"}
    >
      <div ref={el} className="h-full w-full" />
      {overlays.length > 0 && (
        <div className="absolute bottom-3 left-3 flex max-w-[90%] flex-col gap-2">
          {overlays.map((layer, i) => {
            const id = `${layer.type}-${i}`;
            const shown = isVisible(id);
            const type = layer.type;
            return (
              <div key={id} className="flex flex-col gap-1">
                <LayerToggle
                  id={id}
                  visible={shown}
                  onToggle={toggle}
                  label={layer.name ?? type}
                  language={language}
                />
                {type === "pfz" && (
                  <PFZLayer data={layer.data} visible={shown} language={language} />
                )}
                {type === "route" && (
                  <RouteLayer data={layer.data} visible={shown} language={language} />
                )}
                {type === "geofence" && (
                  <GeofenceLayer data={layer.data} visible={shown} language={language} />
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
