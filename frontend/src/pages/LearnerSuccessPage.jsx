import { useEffect, useRef, useState } from 'react'
import LearnerFilters from '../components/learner-success/LearnerFilters'
import EmptyState from '../components/learner-success/EmptyState'
import LearnerCard from '../components/learner-success/LearnerCard'
import Header from '../components/layout/Header'
import PageContainer from '../components/layout/PageContainer'
import { getCohorts, getLearners, getLearnersByCohort } from '../services/learnerSuccessApi'
import { filterLearnersByRisk, sortLearners } from '../utils/learnerPriority'

function SummaryCard({ label, value, tone }) { return <article className={`summary-card summary-card--${tone}`}><span>{label}</span><strong>{value}</strong></article> }

export default function LearnerSuccessPage() {
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState(null)
  const [cohorts, setCohorts] = useState([])
  const [cohortsError, setCohortsError] = useState(false)
  const [selectedCohort, setSelectedCohort] = useState('')
  const [selectedRisk, setSelectedRisk] = useState('all')
  const [selectedSort, setSelectedSort] = useState('priority')
  const requestId = useRef(0)

  const loadLearners = async (cohort = selectedCohort) => {
    const currentRequestId = ++requestId.current
    setError(null)
    setDashboard(null)
    try {
      const nextDashboard = cohort ? await getLearnersByCohort(cohort) : await getLearners()
      if (currentRequestId === requestId.current) setDashboard(nextDashboard)
    } catch (requestError) {
      if (currentRequestId === requestId.current) setError(requestError)
    }
  }

  const loadCohorts = async () => {
    setCohortsError(false)
    try { setCohorts(await getCohorts()) } catch { setCohortsError(true) }
  }

  useEffect(() => {
    loadLearners('')
    loadCohorts()
  }, [])

  const handleCohortChange = (cohort) => {
    setSelectedCohort(cohort)
    loadLearners(cohort)
  }

  const priorityLearners = dashboard
    ? sortLearners(filterLearnersByRisk(dashboard.learners, selectedRisk), selectedSort)
    : []

  return (
    <>
      <Header />
      <PageContainer>
        <section className="page-intro" aria-labelledby="page-title">
          <p className="eyebrow">Espace mentor</p>
          <h1 id="page-title">Learner Success</h1>
          <p>Repérez rapidement les apprenants nécessitant votre attention.</p>
        </section>
        <LearnerFilters cohorts={cohorts} cohort={selectedCohort} risk={selectedRisk} sort={selectedSort} onCohortChange={handleCohortChange} onRiskChange={setSelectedRisk} onSortChange={setSelectedSort} />
        {cohortsError && <p className="cohort-selector__error" role="alert">Impossible de charger les cohortes. La liste générale reste disponible. <button type="button" onClick={loadCohorts}>Réessayer</button></p>}
        {!dashboard && !error && <EmptyState title="Chargement du suivi" description="Récupération des apprenants à prioriser…" />}
        {error && (error.status === 403
          ? <EmptyState title="Cohorte non autorisée" description="Cette cohorte ne vous est pas attribuée. Revenez à toutes les cohortes pour retrouver votre suivi." action={<button className="retry-button" type="button" onClick={() => handleCohortChange('')}>Revenir à toutes les cohortes</button>} />
          : <EmptyState title="Impossible de charger le suivi" description={selectedCohort ? "Cette cohorte n’est plus disponible ou son suivi ne peut pas être chargé. Vous pouvez revenir à toutes les cohortes." : "Vérifiez que le service est disponible, puis réessayez."} action={<button className="retry-button" type="button" onClick={() => loadLearners(selectedCohort)}>Réessayer</button>} />)}
        {dashboard && <>
          <section className="summary" aria-label="Synthèse de suivi">
            <SummaryCard label="Risque élevé" value={dashboard.summary.red} tone="red" />
            <SummaryCard label="Risque modéré" value={dashboard.summary.orange} tone="orange" />
            <SummaryCard label="Apprenants suivis" value={dashboard.summary.total} tone="neutral" />
          </section>
          <section className="priority-list" aria-labelledby="priority-list-title">
            <div className="section-heading"><div><h2 id="priority-list-title">Apprenants nécessitant votre attention</h2><p>{priorityLearners.length} apprenant{priorityLearners.length > 1 ? 's' : ''} à prioriser sur {dashboard.summary.total} suivis.</p></div>{dashboard.dateReference && <span className="reference-date">Données au {dashboard.dateReference}</span>}</div>
            {priorityLearners.length === 0 ? <EmptyState title="Aucun apprenant à prioriser" description={dashboard.learners.some((learner) => learner.riskLevel === 'rouge' || learner.riskLevel === 'orange') ? 'Aucun apprenant ne correspond aux filtres sélectionnés.' : 'Aucun apprenant ne nécessite une attention particulière pour le moment.'} /> : <div className="learner-list">{priorityLearners.map((learner) => <LearnerCard key={learner.id} learner={learner} />)}</div>}
          </section>
        </>}
      </PageContainer>
    </>
  )
}
