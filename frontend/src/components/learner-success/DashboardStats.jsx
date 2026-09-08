function StatCard({ label, value, tone }) {
  return (
    <article className={`summary-card summary-card--${tone}`}>
      <span>{label}</span>
      <strong>{value}</strong>
    </article>
  )
}

export default function DashboardStats({ summary }) {
  return (
    <section className="summary" aria-label="Synthèse de suivi">
      <StatCard label="Risque élevé" value={summary.red} tone="red" />
      <StatCard label="Risque modéré" value={summary.orange} tone="orange" />
      <StatCard label="Total suivi" value={summary.total} tone="neutral" />
    </section>
  )
}
