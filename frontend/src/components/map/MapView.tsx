"use client";
import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import type { Language, MapLayer } from "@/lib/api";
import LayerToggle from "./LayerToggle";
import PFZLayer from "./PFZLayer";
import RouteLayer from "./RouteLayer";
import GeofenceLayer from "./GeofenceLayer";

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

  useEffect(() => {
    map.current = new maplibregl.Map({
      container: el.current!,
      style: "https://demotiles.maplibre.org/style.json",
      center: [72.8, 19.0],
      zoom: 5,
    });
    return () => map.current?.remove();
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

  return (
    <div className="relative h-full w-full">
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
