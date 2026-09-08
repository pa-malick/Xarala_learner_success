const REASON_ICONS = {
  absences_elevees: '🗓',
  absences_moderees: '🗓',
  inactivite_prolongee: '◌',
  inactivite_moderee: '◌',
  progression_faible: '↗',
  progression_moderee: '↗',
  aucun_signal_faible: '•',
}

const REASON_LABELS = {
  absences_elevees: 'Présence',
  absences_moderees: 'Présence',
  inactivite_prolongee: 'Connexions',
  inactivite_moderee: 'Connexions',
  progression_faible: 'Progression',
  progression_moderee: 'Progression',
}

const LEVEL_LABELS = { rouge: 'Critique', orange: 'À surveiller' }

export default function RiskReasonItem({ reason }) {
  return (
    <li className="risk-reason-item">
      <span className="risk-reason-item__icon" aria-hidden="true">{REASON_ICONS[reason.code] ?? '•'}</span>
      <span className="risk-reason-item__content">
        <span className="risk-reason-item__heading"><strong>{REASON_LABELS[reason.code] ?? 'Signal détecté'}</strong><span className={`risk-reason-item__level risk-reason-item__level--${reason.niveau}`}>{LEVEL_LABELS[reason.niveau] ?? reason.niveau}</span></span>
        <span className="risk-reason-item__value">{reason.libelle}</span>
      </span>
    </li>
  )
}
