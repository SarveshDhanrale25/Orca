type PFZLayerProps = {
  data?: unknown;
  visible?: boolean;
};

// PFZ = "suitability, not guarantee of fish presence".
export default function PFZLayer({ data, visible = true }: PFZLayerProps) {
  if (!visible) return null;
  return (
    <div className="text-sm">
      <strong>PFZ layer</strong>
      <div>PFZ is suitability, not guarantee of fish presence</div>
      {data !== undefined ? <pre>{JSON.stringify(data)}</pre> : null}
    </div>
  );
}
