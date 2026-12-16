import { Evidence } from "@/lib/api";

export default function SourceBadge({ source }: { source: string }) {
  return (
    <span className="rounded bg-gray-200 px-2 py-0.5 text-xs font-medium">{source}</span>
  );
}
