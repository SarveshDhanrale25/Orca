"use client";
import { useState } from "react";
import ChatWindow from "@/components/chat/ChatWindow";
import MapView from "@/components/map/MapView";

export default function Home() {
  const [point, setPoint] = useState<{ lat: number; lon: number }>();
  return (
    <main className="grid h-screen grid-cols-1 md:grid-cols-2">
      <ChatWindow
        onResult={(r) => {
          const m = r.map_layers.find((l) => l.type === "marker");
          if (m && typeof m.lat === "number" && typeof m.lon === "number") {
            setPoint({ lat: m.lat, lon: m.lon });
          }
        }}
      />
      <MapView point={point} />
    </main>
  );
}
