import { useState } from 'react'
import { createIntervention } from '../../services/learnerSuccessApi'
import { CURRENT_MENTOR_ID } from '../../config/currentMentor'
import { INTERVENTION_CAUSES } from '../../utils/interventionCauses'

const ACTIONS = [
  { value: 'appel', label: 'Appel' },
  { value: 'entretien', label: 'Entretien' },
  { value: 'autre', label: 'Autre' },
]

function errorMessage(error) {
  if (error.status === 422) return 'Le formulaire est invalide. Vérifiez le type d’intervention et le mentor.'
  if (error.status === 404) return 'Cet apprenant n’existe plus. L’intervention n’a pas été enregistrée.'
  return 'Impossible d’enregistrer l’intervention. Veuillez réessayer.'
}

export default function InterventionForm({ learnerId, onCreated }) {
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
      const intervention = await createIntervention(learnerId, CURRENT_MENTOR_ID, { type_action: typeAction, cause, note })
      setTypeAction('')
      setCause('')
      setNote('')
      setStatus({ success: 'Intervention enregistrée avec succès.', error: '' })
      onCreated(intervention)
    } catch (error) {
      setStatus({ success: '', error: errorMessage(error) })
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <section className="intervention-form" aria-labelledby="intervention-form-title">
      <h2 id="intervention-form-title">Enregistrer une intervention</h2>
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
        {status.success && <p className="form-feedback form-feedback--success" role="status">{status.success}</p>}
        {status.error && <p className="form-feedback form-feedback--error" role="alert">{status.error}</p>}
        <button className="intervention-submit" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Enregistrement…' : 'Enregistrer l’intervention'}</button>
      </form>
    </section>
  )
}
