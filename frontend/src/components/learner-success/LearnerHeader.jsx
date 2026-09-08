import { Link } from 'react-router-dom'
import RiskBadge from './RiskBadge'

export default function LearnerHeader({ learner, backTo = '/learner-success', backState }) {
  return (
    <header className="learner-header" aria-labelledby="detail-title">
      <Link className="back-link learner-header__back" to={backTo} state={backState}>← Retour au suivi des apprenants</Link>
      <div className="learner-header__content">
        <div>
          <p className="eyebrow">Fiche apprenant</p>
          <h1 id="detail-title">{learner.name}</h1>
          <dl className="learner-header__meta">
            <div><dt>Cohorte</dt><dd>{learner.cohort}</dd></div>
            {learner.id && <div><dt>Identifiant</dt><dd>{learner.id}</dd></div>}
          </dl>
        </div>
        <div className="learner-header__risk"><span>Niveau de risque</span><RiskBadge level={learner.riskLevel} /></div>
      </div>
    </header>
  )
}
