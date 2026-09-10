import { useEffect, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import LearnerFilters from '../components/learner-success/LearnerFilters'
import EmptyState from '../components/learner-success/EmptyState'
import DashboardHeader from '../components/learner-success/DashboardHeader'
import DashboardLoading from '../components/learner-success/DashboardLoading'
import DashboardStats from '../components/learner-success/DashboardStats'
import AlertsSummary from '../components/learner-success/AlertsSummary'
import LearnerList from '../components/learner-success/LearnerList'
import PriorityActionCenter from '../components/learner-success/PriorityActionCenter'
import { getAlerts, getCohorts, getLearners, getLearnersByCohort } from '../services/learnerSuccessApi'
import { filterLearnersByRisk, sortLearners } from '../utils/learnerPriority'

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`))
}

export default function LearnerSuccessPage() {
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState(null)
  const [cohorts, setCohorts] = useState([])
  const [cohortsError, setCohortsError] = useState(false)
  const [cohortsLoaded, setCohortsLoaded] = useState(false)
  const [alerts, setAlerts] = useState(null)
  const [alertsLoading, setAlertsLoading] = useState(true)
  const [alertsError, setAlertsError] = useState(false)
  const requestId = useRef(0)
  const loadedCohort = useRef()
  const restoredScroll = useRef(false)

  const requestedCohort = searchParams.get('cohorte') ?? ''
  const selectedCohort = cohortsLoaded && cohorts.includes(requestedCohort) ? requestedCohort : ''
  const selectedRisk = { tous: 'all', rouge: 'rouge', orange: 'orange' }[searchParams.get('risque')] ?? 'all'
  const selectedSort = { priorite: 'priority', inactivite: 'inactivity', absences: 'absences', progression: 'progress' }[searchParams.get('tri')] ?? 'priority'

  const updateSearchParam = (name, value, defaultValue) => {
    const nextParams = new URLSearchParams(searchParams)
    if (value === defaultValue) nextParams.delete(name)
    else nextParams.set(name, value)
    setSearchParams(nextParams)
  }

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
    try { setCohorts(await getCohorts()) } catch { setCohortsError(true) } finally { setCohortsLoaded(true) }
  }

  const loadAlerts = async () => {
    setAlertsLoading(true)
    setAlertsError(false)
    try { setAlerts(await getAlerts()) } catch { setAlertsError(true) } finally { setAlertsLoading(false) }
  }

  useEffect(() => {
    loadCohorts()
    loadAlerts()
  }, [])

  useEffect(() => {
    // Une cohorte dans l'URL doit d'abord etre comparee aux cohortes attribuees.
    // Sans cohorte demandee, la liste generale peut charger sans attendre cette requete.
    if (requestedCohort && !cohortsLoaded) return
    if (loadedCohort.current === selectedCohort) return
    loadedCohort.current = selectedCohort
    loadLearners(selectedCohort)
  }, [cohortsLoaded, requestedCohort, selectedCohort])

  useEffect(() => {
    const invalidCohort = cohortsLoaded && requestedCohort && !cohorts.includes(requestedCohort)
    const invalidRisk = searchParams.has('risque') && !['tous', 'rouge', 'orange'].includes(searchParams.get('risque'))
    const invalidSort = searchParams.has('tri') && !['priorite', 'inactivite', 'absences', 'progression'].includes(searchParams.get('tri'))
    if (!invalidCohort && !invalidRisk && !invalidSort) return
    const nextParams = new URLSearchParams(searchParams)
    if (invalidCohort) nextParams.delete('cohorte')
    if (invalidRisk) nextParams.delete('risque')
    if (invalidSort) nextParams.delete('tri')
    setSearchParams(nextParams, { replace: true })
  }, [cohorts, cohortsLoaded, requestedCohort, searchParams, setSearchParams])

  useEffect(() => {
    const scrollY = location.state?.scrollY
    if (!dashboard || !Number.isFinite(scrollY) || restoredScroll.current) return
    restoredScroll.current = true
    const frame = requestAnimationFrame(() => window.scrollTo({ top: scrollY, behavior: 'auto' }))
    return () => cancelAnimationFrame(frame)
  }, [dashboard, location.state])

  const handleCohortChange = (cohort) => {
    updateSearchParam('cohorte', cohort, '')
  }

  const priorityLearners = dashboard
    ? sortLearners(filterLearnersByRisk(dashboard.learners, selectedRisk), selectedSort)
    : []
  const actionLearners = dashboard ? sortLearners(filterLearnersByRisk(dashboard.learners), 'priority') : []

  return (
    <>
      <DashboardHeader />
      {cohortsError && <p className="cohort-selector__error" role="alert">Impossible de charger les cohortes. La liste générale reste disponible. <button type="button" onClick={loadCohorts}>Réessayer</button></p>}
      {!dashboard && error && <LearnerFilters cohorts={cohorts} cohort={selectedCohort} risk={selectedRisk} sort={selectedSort} onCohortChange={handleCohortChange} onRiskChange={(risk) => updateSearchParam('risque', { all: 'tous', rouge: 'rouge', orange: 'orange' }[risk], 'tous')} onSortChange={(sort) => updateSearchParam('tri', { priority: 'priorite', inactivity: 'inactivite', absences: 'absences', progress: 'progression' }[sort], 'priorite')} />}
      {!dashboard && !error && <DashboardLoading />}
      {error && error.status !== 401 && (error.status === 403
          ? <EmptyState title="Cohorte non autorisée" description="Cette cohorte ne vous est pas attribuée. Revenez à toutes les cohortes pour retrouver votre suivi." action={<button className="retry-button" type="button" onClick={() => handleCohortChange('')}>Revenir à toutes les cohortes</button>} />
          : <EmptyState role="alert" title="Impossible de charger le suivi" description={selectedCohort ? "Cette cohorte n’est plus disponible ou son suivi ne peut pas être chargé. Vous pouvez revenir à toutes les cohortes." : "Vérifiez que le service est disponible, puis réessayez."} action={<button className="retry-button" type="button" onClick={() => loadLearners(selectedCohort)}>Réessayer</button>} />)}
      {dashboard && <>
          <DashboardStats summary={dashboard.summary} />
          <section className="dashboard-action-area" aria-label="À traiter maintenant">
            <AlertsSummary alerts={alerts} loading={alertsLoading} error={alertsError} />
            <PriorityActionCenter learners={actionLearners} detailState={{ from: { pathname: '/learner-success', search: location.search }, scrollY: window.scrollY }} />
          </section>
          <LearnerFilters cohorts={cohorts} cohort={selectedCohort} risk={selectedRisk} sort={selectedSort} onCohortChange={handleCohortChange} onRiskChange={(risk) => updateSearchParam('risque', { all: 'tous', rouge: 'rouge', orange: 'orange' }[risk], 'tous')} onSortChange={(sort) => updateSearchParam('tri', { priority: 'priorite', inactivity: 'inactivite', absences: 'absences', progress: 'progression' }[sort], 'priorite')} />
          <section className="priority-list" aria-labelledby="priority-list-title">
            <div className="section-heading"><div><h2 id="priority-list-title">Tous les apprenants nécessitant votre attention</h2><p>{priorityLearners.length} apprenant{priorityLearners.length > 1 ? 's' : ''} affiché{priorityLearners.length > 1 ? 's' : ''} sur {dashboard.summary.total} suivis.</p></div>{dashboard.dateReference && <span className="reference-date">Données au {formatDate(dashboard.dateReference)}</span>}</div>
            {priorityLearners.length === 0 ? <EmptyState title="Aucun apprenant à prioriser" description={dashboard.learners.some((learner) => learner.riskLevel === 'rouge' || learner.riskLevel === 'orange') ? 'Aucun apprenant ne correspond aux filtres sélectionnés.' : 'Aucun apprenant ne nécessite une attention particulière pour le moment.'} /> : <LearnerList learners={priorityLearners} detailState={{ from: { pathname: '/learner-success', search: location.search }, scrollY: window.scrollY }} />}
          </section>
      </>}
    </>
  )
}
