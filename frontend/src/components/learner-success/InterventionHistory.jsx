import { useEffect, useRef, useState } from 'react'
import { getInterventions } from '../../services/learnerSuccessApi'
import { formatInterventionCause } from '../../utils/interventionCauses'

function formatAction(action) {
  return action.charAt(0).toUpperCase() + action.slice(1)
}

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }).format(new Date(date)).replace(',', ' à')
}

export default function InterventionHistory({ learnerId, refreshToken, onDataChange }) {
  const [interventions, setInterventions] = useState(null)
  const [error, setError] = useState(null)
  const requestId = useRef(0)

  const loadInterventions = async () => {
    const currentRequestId = ++requestId.current
    setInterventions(null)
    setError(null)
    try {
      const nextInterventions = await getInterventions(learnerId)
      if (currentRequestId === requestId.current) {
        setInterventions(nextInterventions)
        onDataChange?.(nextInterventions)
      }
    } catch (requestError) {
      if (currentRequestId === requestId.current) setError(requestError)
    }
  }

  useEffect(() => { loadInterventions() }, [learnerId, refreshToken])

  return (
    <section className="intervention-history" aria-labelledby="intervention-history-title">
      <div className="section-card__heading"><div><p className="eyebrow">Suivi réalisé</p><h2 id="intervention-history-title">Historique des interventions</h2></div>{interventions?.length > 0 && <span className="section-count">{interventions.length}</span>}</div>
      {interventions === null && !error && <p className="activity-status">Chargement de l’historique…</p>}
      {error?.status !== 401 && error && <><p className="activity-status" role="alert">{error.status === 403 ? 'Vous n’avez pas accès à ces données.' : error.status === 404 ? 'Cet historique n’est plus disponible.' : 'Impossible de charger ces données pour le moment.'}</p>{error.status !== 403 && error.status !== 404 && <button className="retry-button" type="button" onClick={loadInterventions}>Réessayer</button>}</>}
      {interventions?.length === 0 && <div className="intervention-history__empty" role="status"><p>Aucune intervention enregistrée pour cet apprenant.</p><span>Les prochaines actions du mentor apparaîtront ici.</span></div>}
      {interventions?.length > 0 && <ul className="intervention-list">{interventions.map((intervention) => <li key={intervention.intervention_id} className="intervention-item"><div className="intervention-item__dot" aria-hidden="true" /><div><h3>{formatAction(intervention.type_action)}</h3><p className="intervention-item__meta">{formatDate(intervention.date)} <span aria-hidden="true">·</span> {intervention.auteur}</p>{intervention.cause != null && <p className="intervention-item__cause">Cause : {formatInterventionCause(intervention.cause)}</p>}{intervention.note != null && <p className="intervention-item__note">Note : {intervention.note}</p>}</div></li>)}</ul>}
    </section>
  )
}
