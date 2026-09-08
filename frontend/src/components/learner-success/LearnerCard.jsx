import { Link } from 'react-router-dom'
import RiskBadge from './RiskBadge'

export default function LearnerCard({ learner, detailState }) {
  return (
    <article className="learner-card" role="row">
      <div className="learner-card__identity" role="cell">
        <h3>{learner.name}</h3>
        <p>{learner.cohort}</p>
      </div>
      <div className="learner-card__risk" role="cell"><RiskBadge level={learner.riskLevel} /></div>
      <dl className="learner-card__metrics" role="cell">
        <div><dt>Absences</dt><dd>{learner.absences} absence{learner.absences > 1 ? 's' : ''}</dd></div>
        <div><dt>Inactivité</dt><dd>{learner.daysSinceLastConnection} jour{learner.daysSinceLastConnection > 1 ? 's' : ''} sans connexion</dd></div>
      </dl>
      <div className="learner-card__progress" role="cell"><span>Progression</span><strong>{learner.progress} %</strong></div>
      <div className="learner-card__action" role="cell">
        <Link className="learner-card__link" aria-label={`Ouvrir la fiche de ${learner.name}`} to={`/learner-success/learners/${learner.id}`} state={{ ...detailState, scrollY: window.scrollY }}>Voir la fiche<span className="sr-only"> de {learner.name}</span></Link>
      </div>
    </article>
  )
}
