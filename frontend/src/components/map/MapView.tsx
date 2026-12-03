"use client";
import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

export default function MapView({ point }: { point?: { lat: number; lon: number } }) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<maplibregl.Map>();
  const marker = useRef<maplibregl.Marker>();

  useEffect(() => {
    map.current = new maplibregl.Map({
      container: el.current!, style: "https://demotiles.maplibre.org/style.json",
      center: [72.8, 19.0], zoom: 5,
    });
    return () => map.current?.remove();
  }, []);

  useEffect(() => {
    if (!point || !map.current) return;
    marker.current?.remove();
    marker.current = new maplibregl.Marker().setLngLat([point.lon, point.lat]).addTo(map.current);
    map.current.flyTo({ center: [point.lon, point.lat], zoom: 8 });
  }, [point]);

  return <div ref={el} className="h-full w-full" />;
}