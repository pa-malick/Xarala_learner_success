import { useEffect, useRef, useState } from 'react'
import { getRecentActivity } from '../../services/learnerSuccessApi'

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(`${date}T00:00:00Z`))
}

function ActivityMetric({ label, value }) {
  return <div className="activity-metric"><dt>{label}</dt><dd>{value}</dd></div>
}

export default function RecentActivity({ learnerId, onDataChange }) {
  const [activity, setActivity] = useState(null)
  const [error, setError] = useState(null)
  const requestId = useRef(0)

  const loadActivity = async () => {
    const currentRequestId = ++requestId.current
    setActivity(null)
    setError(null)
    try {
      const nextActivity = await getRecentActivity(learnerId)
      if (currentRequestId === requestId.current) {
        setActivity(nextActivity)
        onDataChange?.(nextActivity)
      }
    } catch (requestError) {
      if (currentRequestId === requestId.current) setError(requestError)
    }
  }

  useEffect(() => { loadActivity() }, [learnerId])

  if (!activity && !error) return <section className="recent-activity" aria-labelledby="recent-activity-title"><h2 id="recent-activity-title">Évolution récente</h2><div className="section-skeleton" aria-label="Chargement de l’activité récente"><span /><span /><span /></div></section>
  if (error?.status === 401) return null
  if (error) return <section className="recent-activity" aria-labelledby="recent-activity-title"><h2 id="recent-activity-title">Évolution récente</h2><p className="activity-status" role="alert">{error.status === 403 ? 'Vous n’avez pas accès à ces données.' : error.status === 404 ? 'Cette activité récente n’est plus disponible.' : 'Impossible de charger ces données pour le moment.'}</p>{error.status !== 403 && error.status !== 404 && <button className="retry-button" type="button" onClick={loadActivity}>Réessayer</button>}</section>
  if (!activity.historique_disponible) return <section className="recent-activity" aria-labelledby="recent-activity-title"><h2 id="recent-activity-title">Évolution récente</h2><p className="activity-status">Données historiques insuffisantes pour afficher une évolution récente.</p></section>

  const { resume } = activity
  return (
    <section className="recent-activity" aria-labelledby="recent-activity-title">
      <div className="recent-activity__heading"><div><p className="eyebrow">Activité observée</p><h2 id="recent-activity-title">Évolution récente</h2><p>Période observée : {formatDate(activity.periode_debut)} → {formatDate(activity.periode_fin)}</p></div></div>
      <div className="activity-groups">
        <section className="activity-group" aria-labelledby="attendance-title"><h3 id="attendance-title">Présence</h3><dl><ActivityMetric label="Taux de présence" value={`${resume.taux_presence} %`} /><ActivityMetric label="Jours présents" value={resume.jours_presents} /><ActivityMetric label="Jours absents" value={resume.jours_absents} /></dl></section>
        <section className="activity-group" aria-labelledby="connections-title"><h3 id="connections-title">Connexions</h3><dl><ActivityMetric label="Total des connexions" value={resume.total_connexions} /><ActivityMetric label="Moyenne par jour" value={resume.moyenne_connexions_par_jour} /><ActivityMetric label="Jours avec connexion" value={resume.jours_avec_connexion} /></dl></section>
        <section className="activity-group" aria-labelledby="progress-title"><h3 id="progress-title">Progression</h3><dl><ActivityMetric label="Progression de départ" value={`${resume.progression_debut} %`} /><ActivityMetric label="Progression actuelle" value={`${resume.progression_fin} %`} /><ActivityMetric label="Progression gagnée" value={`+${resume.progression_gagnee} pts`} /></dl></section>
      </div>
    </section>
  )
}
