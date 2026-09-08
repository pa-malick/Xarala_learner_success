import { useState } from 'react'
import { createIntervention } from '../../services/learnerSuccessApi'
import { INTERVENTION_CAUSES } from '../../utils/interventionCauses'
import { useToast } from '../../context/ToastContext'

const ACTIONS = [
  { value: 'appel', label: 'Appel' },
  { value: 'entretien', label: 'Entretien' },
  { value: 'autre', label: 'Autre' },
]

function errorMessage(error) {
  if (error.status === 422) return 'Le formulaire est invalide. Vérifiez le type d’intervention et les informations saisies.'
  if (error.status === 404) return 'Cet apprenant n’existe plus. L’intervention n’a pas été enregistrée.'
  if (error.status === 403) return 'Vous n’avez pas accès à ces données.'
  return 'Impossible d’enregistrer l’intervention pour le moment.'
}

export default function InterventionForm({ learnerId, onCreated }) {
  const { showToast } = useToast()
  const [typeAction, setTypeAction] = useState('')
  const [cause, setCause] = useState('')
  const [note, setNote] = useState('')
  const [status, setStatus] = useState({ success: '', error: '' })
  const [isSubmitting, setIsSubmitting] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    if (isSubmitting) return
    setStatus({ success: '', error: '' })
    setIsSubmitting(true)
    try {
      const intervention = await createIntervention(learnerId, { type_action: typeAction, cause, note })
      setTypeAction('')
      setCause('')
      setNote('')
      setStatus({ success: '', error: '' })
      showToast({ message: 'Intervention enregistrée.' })
      onCreated(intervention)
    } catch (error) {
      setStatus({ success: '', error: error.status === 401 ? '' : errorMessage(error) })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <section className="intervention-form" aria-labelledby="intervention-form-title">
      <div className="section-card__heading"><div><p className="eyebrow">Suivi mentor</p><h2 id="intervention-form-title">Enregistrer une intervention</h2><p>Consignez l’action et son contexte pour assurer la continuité du suivi.</p></div></div>
      <form onSubmit={submit}>
        <label htmlFor="intervention-type">Type d’intervention</label>
        <select id="intervention-type" value={typeAction} onChange={(event) => setTypeAction(event.target.value)} required disabled={isSubmitting}>
          <option value="">Sélectionner une action</option>
          {ACTIONS.map((action) => <option key={action.value} value={action.value}>{action.label}</option>)}
        </select>
        <label htmlFor="intervention-cause">Cause identifiée <span className="form-optional">(facultative)</span></label>
        <select id="intervention-cause" value={cause} onChange={(event) => setCause(event.target.value)} disabled={isSubmitting}>
          <option value="">Aucune cause renseignée</option>
          {INTERVENTION_CAUSES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
        </select>
        <label htmlFor="intervention-note">Note <span className="form-optional">(facultative)</span></label>
        <textarea id="intervention-note" value={note} onChange={(event) => setNote(event.target.value)} disabled={isSubmitting} rows="3" />
        {status.error && <p className="form-feedback form-feedback--error" role="alert">{status.error}</p>}
        <button className="intervention-submit" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Enregistrement…' : 'Enregistrer l’intervention'}</button>
      </form>
    </section>
  )
}
