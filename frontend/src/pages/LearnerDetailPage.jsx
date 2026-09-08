import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import EmptyState from '../components/learner-success/EmptyState'
import LearnerHeader from '../components/learner-success/LearnerHeader'
import RiskReasons from '../components/learner-success/RiskReasons'
import RecentActivity from '../components/learner-success/RecentActivity'
import InterventionForm from '../components/learner-success/InterventionForm'
import InterventionHistory from '../components/learner-success/InterventionHistory'
import ReengagementSection from '../components/learner-success/ReengagementSection'
import TemporarySituation from '../components/learner-success/TemporarySituation'
import { getLearnerById } from '../services/learnerSuccessApi'

export default function LearnerDetailPage() {
  const { learnerId } = useParams()
  const [learner, setLearner] = useState(null)
  const [error, setError] = useState(null)
  const [interventionsVersion, setInterventionsVersion] = useState(0)

  const loadLearner = async () => {
    setLearner(null)
    setError(null)
    try { setLearner(await getLearnerById(learnerId)) } catch (requestError) { setError(requestError) }
  }

  useEffect(() => { loadLearner() }, [learnerId])

  return (
    <>
        {!learner && !error && <EmptyState title="Chargement de la fiche" description="Récupération des informations de l’apprenant…" />}
        {error?.status === 404 && <EmptyState title="Apprenant introuvable" description="Cette fiche n’existe pas ou n’est plus accessible." action={<Link className="retry-button" to="/learner-success">Retour à Learner Success</Link>} />}
        {/* Un refus d'acces n'est pas une panne : reessayer echouera toujours.
            On le dit, et on ramene le mentor vers ce qu'il a le droit de voir. */}
        {error?.status === 403 && <EmptyState title="Apprenant hors de vos cohortes" description="Cet apprenant n’appartient à aucune des cohortes qui vous sont attribuées." action={<Link className="retry-button" to="/learner-success">Retour à Learner Success</Link>} />}
        {error && error.status !== 404 && error.status !== 403 && <EmptyState title="Impossible de charger la fiche" description="Vérifiez que le service est disponible, puis réessayez." action={<button className="retry-button" type="button" onClick={loadLearner}>Réessayer</button>} />}
        {learner && <main className="learner-detail">
          <LearnerHeader learner={learner} />
          <TemporarySituation learnerId={learner.id} />
          <div className="learner-detail__grid">
            <RiskReasons reasons={learner.reasons} />
            <RecentActivity learnerId={learner.id} />
            <InterventionForm learnerId={learner.id} onCreated={() => setInterventionsVersion((version) => version + 1)} />
            <ReengagementSection learnerId={learner.id} refreshKey={interventionsVersion} />
          </div>
          <InterventionHistory learnerId={learner.id} refreshToken={interventionsVersion} />
        </main>}
    </>
  )
}
