import { Link } from 'react-router-dom'
import RiskBadge from './RiskBadge'

export default function LearnerCard({ learner }) {
  return (
    <article className="learner-card">
      <div className="learner-card__heading">
        <div><h3>{learner.name}</h3><p>{learner.cohort}</p></div>
        <RiskBadge level={learner.riskLevel} />
      </div>
      <dl className="learner-card__metrics">
        <div><dt>Absences</dt><dd>{learner.absences}</dd></div>
        <div><dt>Dernière connexion</dt><dd>{learner.daysSinceLastConnection} j</dd></div>
        <div><dt>Progression</dt><dd>{learner.progress} %</dd></div>
      </dl>
      <Link className="learner-card__link" aria-label={`Ouvrir la fiche de ${learner.name}`} to={`/learner-success/learners/${learner.id}`}>Ouvrir la fiche<span className="sr-only"> de {learner.name}</span></Link>
    </article>
  )
}
