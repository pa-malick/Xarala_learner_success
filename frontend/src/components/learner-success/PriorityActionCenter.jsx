import { Link } from 'react-router-dom'
import RiskBadge from './RiskBadge'

const MAX_PRIORITY_LEARNERS = 4

function mainSignal(learner) {
  if (learner.daysSinceLastConnection != null) {
    const days = learner.daysSinceLastConnection
    return `${days} jour${days > 1 ? 's' : ''} sans connexion`
  }
  const absences = learner.absences ?? 0
  return `${absences} absence${absences > 1 ? 's' : ''}`
}

export default function PriorityActionCenter({ learners, detailState }) {
  const preview = learners.slice(0, MAX_PRIORITY_LEARNERS)

  return (
    <section className="action-center" aria-labelledby="action-center-title">
      <div className="action-center__heading">
        <div>
          <p className="eyebrow">Priorisation mentor</p>
          <h2 id="action-center-title">À traiter maintenant</h2>
          <p>Les apprenants sont présentés selon l’ordre de priorité déjà défini.</p>
        </div>
        {learners.length > MAX_PRIORITY_LEARNERS && <span className="action-center__count">{learners.length} signalés</span>}
      </div>
      {preview.length === 0 ? (
        <p className="action-center__empty">Aucun apprenant signalé actuellement.</p>
      ) : (
        <div className="action-center__learners" aria-label="Apprenants prioritaires">
          {preview.map((learner) => (
            <article className="priority-learner" key={learner.id}>
              <div>
                <h3>{learner.name}</h3>
                <p>{learner.cohort}</p>
              </div>
              <RiskBadge level={learner.riskLevel} />
              <p className="priority-learner__signal"><span>Signal visible</span>{mainSignal(learner)}</p>
              <p className="priority-learner__progress"><span>Progression</span>{learner.progress} %</p>
              <Link className="learner-card__link" aria-label={`Ouvrir la fiche prioritaire de ${learner.name}`} to={`/learner-success/learners/${learner.id}`} state={{ ...detailState, scrollY: window.scrollY }}>Voir la fiche<span className="sr-only"> de {learner.name}</span></Link>
            </article>
          ))}
        </div>
      )}
    </section>
  )
}

export { MAX_PRIORITY_LEARNERS }
