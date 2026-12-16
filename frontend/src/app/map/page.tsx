"use client";
import { useState } from "react";
import ChatWindow from "@/components/chat/ChatWindow";
import MapView from "@/components/map/MapView";
import { isMarker, MapLayer } from "@/lib/api";

export default function MapPage() {
  const [point, setPoint] = useState<{ lat: number; lon: number }>();
  const [layers, setLayers] = useState<MapLayer[]>([]);
  return (
    <main className="grid h-screen grid-cols-1 md:grid-cols-2">
      <ChatWindow
        onResult={(r) => {
          setLayers(r.map_layers);
          const m = r.map_layers.find(isMarker);
          if (m) setPoint({ lat: m.lat, lon: m.lon });
        }}
      />
      <MapView point={point} layers={layers} />
    </main>
  );
}
