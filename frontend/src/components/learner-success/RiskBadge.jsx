const RISK_LABELS = { rouge: 'Risque élevé', orange: 'Risque modéré' }

export default function RiskBadge({ level }) {
  const label = RISK_LABELS[level]
  if (!label) return null
  return <span className={`risk-badge risk-badge--${level}`}>{label}</span>
}
