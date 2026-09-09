
const REENGAGEMENT_LABELS = {
  reprise_detectee: 'Reprise détectée',
  pas_encore_de_reprise: 'Pas encore de reprise',
  donnees_insuffisantes: 'Données insuffisantes',
  aucune_intervention: 'Aucune intervention',
}

const RISK_SIGNAL_LABELS = {
  inactivite_prolongee: 'Inactivité',
  absences_elevees: 'Absences',
  progression_faible: 'Progression',
}

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(new Date(date))
}

function formatAction(action) {
  return action ? action.charAt(0).toUpperCase() + action.slice(1) : 'Intervention'
}

function compactRiskValue(label) {
  return label?.replace(/\s*\(seuil[^)]*\)/i, '')
}

export default function LearnerDecisionSummary({ learner, activity, temporarySituation, interventions, reengagement }) {
  const activeSituation = temporarySituation?.situation_en_cours
  const latestIntervention = interventions?.[0]
  const riskSignals = (learner.reasons ?? []).filter((reason) => RISK_SIGNAL_LABELS[reason.code]).slice(0, 3)
  const reengagementLabel = reengagement ? (REENGAGEMENT_LABELS[reengagement.etat] ?? reengagement.libelle ?? 'Données insuffisantes') : 'Chargement du suivi…'
  const nextAction = activeSituation
    ? { href: '#temporary-situation-title', label: 'Clôturer la situation temporaire' }
    : interventions?.length === 0
      ? { href: '#intervention-form-title', label: 'Enregistrer une intervention' }
      : { href: '#reengagement-title', label: 'Consulter l’évolution' }

  return (
    <section className="learner-decision-summary" aria-labelledby="decision-summary-title">
      <div className="learner-decision-summary__heading">
        <div><p className="eyebrow">Première lecture</p><h2 id="decision-summary-title">Résumé décisionnel</h2></div>
        <span className="learner-decision-summary__label">Niveau de risque affiché ci-dessus</span>
      </div>
      <div className="learner-decision-summary__grid">
        <div className="learner-decision-summary__item">
          <h3>Signaux principaux</h3>
          {riskSignals.length > 0 ? <ul>{riskSignals.map((reason) => <li key={`${reason.code}-${reason.libelle}`}><strong>{RISK_SIGNAL_LABELS[reason.code]}</strong><span>{compactRiskValue(reason.libelle)}</span></li>)}</ul> : <p>Aucun signal de risque disponible.</p>}
          {activity?.historique_disponible && activity.resume?.progression_fin != null && !riskSignals.some((reason) => reason.code === 'progression_faible') && <p className="learner-decision-summary__metric">Progression actuelle : {activity.resume.progression_fin} %</p>}
        </div>
        <div className="learner-decision-summary__item">
          <h3>Situation temporaire</h3>
          {temporarySituation === undefined ? <p>Chargement de la situation…</p> : activeSituation ? <p><strong>Situation temporaire en cours</strong><span>{activeSituation.motif}</span></p> : <p>Aucune situation temporaire</p>}
        </div>
        <div className="learner-decision-summary__item">
          <h3>Dernière intervention</h3>
          {interventions === undefined ? <p>Chargement des interventions…</p> : latestIntervention ? <p><strong>{formatAction(latestIntervention.type_action)} — {formatDate(latestIntervention.date)}</strong></p> : <p>Aucune intervention enregistrée</p>}
        </div>
        <div className="learner-decision-summary__item learner-decision-summary__follow-up">
          <h3>État du suivi</h3>
          <p>{reengagementLabel}</p>
          <a className="button button--secondary" href={nextAction.href}>{nextAction.label}</a>
        </div>
      </div>
    </section>
  )
}
