export function MetricCard({ label, value, note, tone = "neutral" }: { label: string; value: string; note: string; tone?: "good" | "warning" | "neutral" }) {
  return <article className={`analytics-metric ${tone}`}><span>{label}</span><strong>{value}</strong><p>{note}</p></article>;
}
