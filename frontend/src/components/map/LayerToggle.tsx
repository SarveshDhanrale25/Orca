type LayerToggleProps = {
  id: string;
  visible: boolean;
  onToggle: (id: string, visible: boolean) => void;
};

export default function LayerToggle({ id, visible, onToggle }: LayerToggleProps) {
  return (
    <button
      className="rounded border px-2 py-1 text-sm"
      onClick={() => onToggle(id, !visible)}
    >
      {visible ? `Hide ${id}` : `Show ${id}`}
    </button>
  );
}
