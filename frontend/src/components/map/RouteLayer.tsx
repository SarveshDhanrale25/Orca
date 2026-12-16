type RouteLayerProps = {
  data?: unknown;
  visible?: boolean;
};

// Routes are "not a guaranteed safe route".
export default function RouteLayer({ data, visible = true }: RouteLayerProps) {
  if (!visible) return null;
  return (
    <div className="text-sm">
      <strong>Route layer</strong>
      <div>Route is not a guaranteed safe route</div>
      {data !== undefined ? <pre>{JSON.stringify(data)}</pre> : null}
    </div>
  );
}
