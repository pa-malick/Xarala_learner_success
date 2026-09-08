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
    description: 'Aucun suivi post-intervention ne peut encore être calculé.',
    tone: 'neutral',
  },
}

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`))
}

function formatValue(signal) {
  const value = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 }).format(signal)
  return value
}

function formatSignalValue(code, value) {
  const formattedValue = formatValue(value)
  return code === 'presence' || code === 'progression' ? `${formattedValue} %` : formattedValue
}

function ReengagementSignal({ signal }) {
  return (
    <article className="reengagement-signal">
      <h3>{signal.libelle}</h3>
      <dl className="reengagement-signal__values">
        <div><dt>Avant</dt><dd>{formatSignalValue(signal.code, signal.avant)}</dd></div>
        <div><dt>Après</dt><dd>{formatSignalValue(signal.code, signal.apres)}</dd></div>
      </dl>
      <p className={signal.en_hausse ? 'reengagement-signal__trend reengagement-signal__trend--up' : 'reengagement-signal__trend reengagement-signal__trend--steady'}>
        {signal.en_hausse ? '↑ En hausse' : '↔ Pas de hausse'}
      </p>
    </article>
  )
}

export default function ReengagementSection({ learnerId, refreshKey = 0 }) {
  const [reengagement, setReengagement] = useState(null)
  const [error, setError] = useState(false)
  const requestId = useRef(0)

  const loadReengagement = async () => {
    const currentRequestId = ++requestId.current
    setReengagement(null)
    setError(false)
    try {
      const nextReengagement = await getReengagement(learnerId)
      if (currentRequestId === requestId.current) setReengagement(nextReengagement)
    } catch {
      if (currentRequestId === requestId.current) setError(true)
    }
  }

  useEffect(() => { loadReengagement() }, [learnerId, refreshKey])

  if (!reengagement && !error) return <section className="reengagement-section" aria-labelledby="reengagement-title"><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status">Chargement du suivi post-intervention…</p></section>
  if (error) return <section className="reengagement-section" aria-labelledby="reengagement-title"><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status" role="alert">Impossible de charger le suivi post-intervention.</p><button className="retry-button" type="button" onClick={loadReengagement}>Réessayer</button></section>

  const state = STATE_CONTENT[reengagement.etat] ?? { title: reengagement.libelle, description: '', tone: 'neutral' }
  const signals = reengagement.signaux ?? []
  return (
    <section className="reengagement-section" aria-labelledby="reengagement-title">
      <div className="reengagement-section__heading">
        <div><p className="eyebrow">Impact du suivi</p><h2 id="reengagement-title">Après l’intervention</h2><p className="reengagement-status">Suivi de l’activité depuis la dernière intervention.</p></div>
        <span className={`reengagement-state reengagement-state--${state.tone}`}>{state.title}</span>
      </div>
      <p className="reengagement-section__description">{state.description}</p>
      {reengagement.date_intervention && <dl className="reengagement-observation"><div><dt>Dernière intervention</dt><dd>{formatDate(reengagement.date_intervention)}</dd></div><div><dt>Jours observés avant</dt><dd>{reengagement.jours_observes_avant}</dd></div><div><dt>Jours observés après</dt><dd>{reengagement.jours_observes_apres}</dd></div></dl>}
      {signals.length > 0 ? <div className="reengagement-signals">{signals.map((signal) => <ReengagementSignal key={signal.code} signal={signal} />)}</div> : reengagement.etat === 'reprise_detectee' && <p className="reengagement-status">Aucun signal comparatif n’est disponible.</p>}
    </section>
  )
}
