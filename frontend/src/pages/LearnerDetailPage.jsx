import { Link } from 'react-router-dom'
import Header from '../components/layout/Header'
import PageContainer from '../components/layout/PageContainer'

export default function LearnerDetailPage() {
  return (
    <>
      <Header />
      <PageContainer>
        <Link className="back-link" to="/learner-success">← Retour au suivi des apprenants</Link>
        <section className="page-intro" aria-labelledby="detail-title">
          <p className="eyebrow">Fiche apprenant</p>
          <h1 id="detail-title">Suivi apprenant</h1>
          <p>Cette fiche présentera prochainement les signaux, l’évolution et les actions de suivi.</p>
        </section>

        <div className="detail-placeholder" aria-label="Rubriques de la fiche apprenant à venir">
          <span>Pourquoi cet apprenant est signalé ?</span>
          <span>Évolution récente</span>
          <span>Intervention</span>
          <span>Historique</span>
          <span>Réengagement</span>
          <span>Situation temporaire</span>
        </div>
      </PageContainer>
    </>
  )
}
