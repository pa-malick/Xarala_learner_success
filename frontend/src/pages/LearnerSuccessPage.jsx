import { useEffect, useState } from 'react'
import EmptyState from '../components/learner-success/EmptyState'
import LearnerCard from '../components/learner-success/LearnerCard'
import Header from '../components/layout/Header'
import PageContainer from '../components/layout/PageContainer'
import { getLearners } from '../services/learnerSuccessApi'

function SummaryCard({ label, value, tone }) { return <article className={`summary-card summary-card--${tone}`}><span>{label}</span><strong>{value}</strong></article> }

export default function LearnerSuccessPage() {
  const [dashboard, setDashboard] = useState(null)
  const [error, setError] = useState(false)
  const loadLearners = async () => {
    setError(false)
    setDashboard(null)
    try { setDashboard(await getLearners()) } catch { setError(true) }
  }

  useEffect(() => { loadLearners() }, [])

  return (
    <>
      <Header />
      <PageContainer>
        <section className="page-intro" aria-labelledby="page-title">
          <p className="eyebrow">Espace mentor</p>
          <h1 id="page-title">Learner Success</h1>
          <p>Repérez rapidement les apprenants nécessitant votre attention.</p>
        </section>
        {!dashboard && !error && <EmptyState title="Chargement du suivi" description="Récupération des apprenants à prioriser…" />}
        {error && <EmptyState title="Impossible de charger le suivi" description="Vérifiez que le service est disponible, puis réessayez." action={<button className="retry-button" type="button" onClick={loadLearners}>Réessayer</button>} />}
        {dashboard && <>
          <section className="summary" aria-label="Synthèse de suivi">
            <SummaryCard label="Risque élevé" value={dashboard.summary.red} tone="red" />
            <SummaryCard label="Risque modéré" value={dashboard.summary.orange} tone="orange" />
            <SummaryCard label="Apprenants suivis" value={dashboard.summary.total} tone="neutral" />
          </section>
          <section className="priority-list" aria-labelledby="priority-list-title">
            <div className="section-heading"><div><h2 id="priority-list-title">Apprenants nécessitant votre attention</h2><p>Classés par niveau de risque, puis par durée d’inactivité.</p></div>{dashboard.dateReference && <span className="reference-date">Données au {dashboard.dateReference}</span>}</div>
            {dashboard.learners.length === 0 ? <EmptyState title="Aucun apprenant à prioriser" description="Aucun apprenant ne nécessite une attention particulière pour le moment." /> : <div className="learner-list">{dashboard.learners.map((learner) => <LearnerCard key={learner.id} learner={learner} />)}</div>}
          </section>
        </>}
      </PageContainer>
    </>
  )
}
