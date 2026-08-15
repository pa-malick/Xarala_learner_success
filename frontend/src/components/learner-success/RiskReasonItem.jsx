const REASON_ICONS = {
  absences_elevees: '🗓',
  absences_moderees: '🗓',
  inactivite_prolongee: '◌',
  inactivite_moderee: '◌',
  progression_faible: '↗',
  progression_moderee: '↗',
  aucun_signal_faible: '•',
}

export default function RiskReasonItem({ reason }) {
  return (
    <li className="risk-reason-item">
      <span className="risk-reason-item__icon" aria-hidden="true">{REASON_ICONS[reason.code] ?? '•'}</span>
      <span>{reason.libelle}</span>
    </li>
  )
}
