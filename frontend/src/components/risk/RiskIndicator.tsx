type RiskLike = {
  level?: unknown;
  risk_level?: unknown;
  status?: unknown;
};

export default function RiskIndicator({ risk }: { risk?: RiskLike | null }) {
  if (!risk) return null;
  const level = risk.level ?? risk.risk_level ?? risk.status;
  if (typeof level !== "string") return null;
  return (
    <div className="rounded bg-blue-50 p-2 text-sm text-blue-900">
      Risk: {level}
    </div>
  );
}
