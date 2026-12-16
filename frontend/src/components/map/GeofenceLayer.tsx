type GeofenceLayerProps = {
  data?: unknown;
  visible?: boolean;
};

// Geofence overlays: restricted zones and EEZ.
export default function GeofenceLayer({ data, visible = true }: GeofenceLayerProps) {
  if (!visible) return null;
  return (
    <div className="text-sm">
      <strong>Geofence layer</strong>
      <div>Restricted zones and EEZ overlays</div>
      {data !== undefined ? <pre>{JSON.stringify(data)}</pre> : null}
    </div>
  );
}
