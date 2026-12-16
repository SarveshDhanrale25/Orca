const COLORS: Record<string, string> = {
  fresh: "bg-green-100 text-green-800",
  aging: "bg-yellow-100 text-yellow-800",
  stale: "bg-red-100 text-red-800",
  unknown: "bg-gray-100 text-gray-800",
};

export default function FreshnessTag({ freshness }: { freshness: string }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs ${COLORS[freshness] ?? COLORS.unknown}`}>
      {freshness}
    </span>
  );
}
