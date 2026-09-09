import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import EmptyState from '../components/learner-success/EmptyState'
import AccessDeniedState from '../components/learner-success/AccessDeniedState'
import LearnerHeader from '../components/learner-success/LearnerHeader'
import RiskReasons from '../components/learner-success/RiskReasons'
import RecentActivity from '../components/learner-success/RecentActivity'
import InterventionForm from '../components/learner-success/InterventionForm'
import InterventionHistory from '../components/learner-success/InterventionHistory'
import ReengagementSection from '../components/learner-success/ReengagementSection'
import TemporarySituation from '../components/learner-success/TemporarySituation'
import LearnerDecisionSummary from '../components/learner-success/LearnerDecisionSummary'
import { getLearnerById } from '../services/learnerSuccessApi'

export default function LearnerDetailPage() {
  const { learnerId } = useParams()
  const location = useLocation()
  const [learner, setLearner] = useState(null)
  const [error, setError] = useState(null)
  const [interventionsVersion, setInterventionsVersion] = useState(0)
  const [activity, setActivity] = useState(undefined)
  const [temporarySituation, setTemporarySituation] = useState(undefined)
  const [interventions, setInterventions] = useState(undefined)
  const [reengagement, setReengagement] = useState(undefined)
  const requestId = useRef(0)
  const returnContext = location.state?.from?.pathname === '/learner-success' ? location.state : null
  const backTo = returnContext ? `${returnContext.from.pathname}${returnContext.from.search ?? ''}` : '/learner-success'
  const backState = returnContext ? { scrollY: returnContext.scrollY } : undefined

  const loadLearner = async () => {
    const currentRequestId = ++requestId.current
    setLearner(null)
    setError(null)
    try {
      const nextLearner = await getLearnerById(learnerId)
      if (currentRequestId === requestId.current) {
        setLearner(nextLearner)
        setActivity(undefined)
        setTemporarySituation(undefined)
        setInterventions(undefined)
        setReengagement(undefined)
      }
    } catch (requestError) {
      if (currentRequestId === requestId.current) setError(requestError)
    }
  }

  useEffect(() => { loadLearner() }, [learnerId])

  return (
    <>
        {!learner && !error && <section className="detail-loading" aria-busy="true" aria-label="Chargement de la fiche"><h1 className="sr-only">Chargement de la fiche</h1><span className="detail-loading__header" /><div className="detail-loading__sections"><span className="detail-loading__section" /><span className="detail-loading__section" /></div></section>}
        {error?.status === 404 && <EmptyState title="Apprenant introuvable" description="Cette fiche n’existe pas ou n’est plus accessible." action={<Link className="retry-button" to={backTo} state={backState}>Retour à Learner Success</Link>} />}
        {/* Un refus d'acces n'est pas une panne : reessayer echouera toujours.
            On le dit, et on ramene le mentor vers ce qu'il a le droit de voir. */}
        {error?.status === 403 && <AccessDeniedState backTo={backTo} backState={backState} />}
        {error && error.status !== 401 && error.status !== 404 && error.status !== 403 && <EmptyState title="Impossible de charger la fiche" description="Impossible de charger ces données pour le moment." action={<button className="retry-button" type="button" onClick={loadLearner}>Réessayer</button>} />}
        {learner && <main className="learner-detail">
          <LearnerHeader learner={learner} backTo={backTo} backState={backState} />
          <LearnerDecisionSummary learner={learner} activity={activity} temporarySituation={temporarySituation} interventions={interventions} reengagement={reengagement} />
          <div className="learner-detail__narrative">
            <RiskReasons reasons={learner.reasons} />
            <TemporarySituation learnerId={learner.id} onDataChange={setTemporarySituation} />
            <div className="learner-detail__action-impact">
              <InterventionForm learnerId={learner.id} onCreated={() => setInterventionsVersion((version) => version + 1)} />
              <ReengagementSection learnerId={learner.id} refreshKey={interventionsVersion} onDataChange={setReengagement} />
            </div>
          </div>
          <RecentActivity learnerId={learner.id} onDataChange={setActivity} />
          <InterventionHistory learnerId={learner.id} refreshToken={interventionsVersion} onDataChange={setInterventions} />
        </main>}
    </>
  )
}
