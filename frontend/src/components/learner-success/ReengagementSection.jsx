import { useEffect, useRef, useState } from 'react'
import { getReengagement } from '../../services/learnerSuccessApi'

const STATE_CONTENT = {
  reprise_detectee: {
    title: 'Reprise détectée',
    description: 'Une reprise de l’activité est observée depuis la dernière intervention.',
    tone: 'positive',
  },
  pas_encore_de_reprise: {
    title: 'Pas encore de reprise',
    description: 'Aucun signe de reprise n’est encore observé.',
    tone: 'neutral',
  },
  donnees_insuffisantes: {
    title: 'Données insuffisantes',
    description: 'Il est encore trop tôt pour conclure sur le réengagement de cet apprenant.',
    tone: 'neutral',
  },
  aucune_intervention: {
    title: 'Aucune intervention',
    description: 'Aucune intervention n’a encore été enregistrée pour cet apprenant.',
    tone: 'neutral',
  },
}

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`))
}

function formatValue(value) {
  return new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(value)
}

const COMPARISON_METRICS = [
  { key: 'taux_presence', signalCode: 'presence', label: 'Présence', format: (value) => `${formatValue(value)} %` },
  { key: 'moyenne_connexions_par_jour', signalCode: 'connexions', label: 'Connexions', format: (value) => `${formatValue(value)} / jour` },
  { key: 'progression_gagnee', signalCode: 'progression', label: 'Progression gagnée', format: (value) => `${formatValue(value)} pts` },
]

function isAvailable(value) {
  return value !== null && value !== undefined
}

function ReengagementComparison({ resumeAvant, resumeApres, signals }) {
  const signalsByCode = new Map(signals.map((signal) => [signal.code, signal]))
  const metrics = COMPARISON_METRICS
    .filter(({ key }) => isAvailable(resumeAvant?.[key]) || isAvailable(resumeApres?.[key]))
    .map((metric) => ({ ...metric, avant: resumeAvant?.[metric.key], apres: resumeApres?.[metric.key], signal: signalsByCode.get(metric.signalCode) }))

  if (metrics.length === 0) return null

  return (
    <section className="reengagement-comparison" aria-label="Comparaison de l’activité avant et après l’intervention">
      <h3>Comparaison de l’activité</h3>
      <div className="reengagement-comparison__head" aria-hidden="true"><span>Indicateur</span><span>Avant intervention</span><span>Après intervention</span></div>
      <dl className="reengagement-comparison__metrics">
        {metrics.map((metric) => (
          <div className="reengagement-comparison__metric" key={metric.key}>
            <dt>{metric.label}</dt>
            <dd data-label="Avant intervention">{isAvailable(metric.avant) ? metric.format(metric.avant) : 'Non disponible'}</dd>
            <dd data-label="Après intervention">
              {isAvailable(metric.apres) ? metric.format(metric.apres) : 'Non disponible'}
              {metric.signal?.en_hausse && <span className="reengagement-comparison__trend">↑ En hausse</span>}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

export default function ReengagementSection({ learnerId, refreshKey = 0, onDataChange }) {
  const [reengagement, setReengagement] = useState(null)
  const [error, setError] = useState(null)
  const requestId = useRef(0)

  const loadReengagement = async () => {
    const currentRequestId = ++requestId.current
    setReengagement(null)
    setError(null)
    try {
      const nextReengagement = await getReengagement(learnerId)
      if (currentRequestId === requestId.current) {
        setReengagement(nextReengagement)
        onDataChange?.(nextReengagement)
      }
    } catch (requestError) {
      if (currentRequestId === requestId.current) setError(requestError)
    }
  }

  useEffect(() => { loadReengagement() }, [learnerId, refreshKey])

  if (!reengagement && !error) return <section className="reengagement-section" aria-labelledby="reengagement-title"><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status">Chargement du suivi post-intervention…</p></section>
  if (error?.status === 401) return null
  if (error) return <section className="reengagement-section" aria-labelledby="reengagement-title"><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status" role="alert">{error.status === 403 ? 'Vous n’avez pas accès à ces données.' : error.status === 404 ? 'Ce suivi post-intervention n’est plus disponible.' : 'Impossible de charger ces données pour le moment.'}</p>{error.status !== 403 && error.status !== 404 && <button className="retry-button" type="button" onClick={loadReengagement}>Réessayer</button>}</section>

  const state = STATE_CONTENT[reengagement.etat] ?? { title: reengagement.libelle, description: '', tone: 'neutral' }
  const signals = reengagement.signaux ?? []
  const hasObservation = reengagement.date_intervention || isAvailable(reengagement.jours_observes_avant) || isAvailable(reengagement.jours_observes_apres)
  return (
    <section className="reengagement-section" aria-labelledby="reengagement-title">
      <div className="reengagement-section__heading">
        <div><p className="eyebrow">Étape 4 · Impact du suivi</p><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status">Suivi de l’activité depuis la dernière intervention.</p></div>
        <span className={`reengagement-state reengagement-state--${state.tone}`}>{state.title}</span>
      </div>
      <p className="reengagement-section__description">{state.description}</p>
      {hasObservation && <dl className="reengagement-observation">
        {reengagement.date_intervention && <div><dt>Dernière intervention</dt><dd>{formatDate(reengagement.date_intervention)}</dd></div>}
        {isAvailable(reengagement.jours_observes_avant) && <div><dt>Jours observés avant</dt><dd>{reengagement.jours_observes_avant}</dd></div>}
        {isAvailable(reengagement.jours_observes_apres) && <div><dt>Jours observés après</dt><dd>{reengagement.jours_observes_apres}</dd></div>}
      </dl>}
      {reengagement.etat !== 'aucune_intervention' && <ReengagementComparison resumeAvant={reengagement.resume_avant} resumeApres={reengagement.resume_apres} signals={signals} />}
    </section>
  )
}
