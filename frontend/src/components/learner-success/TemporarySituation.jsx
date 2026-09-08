import { useEffect, useRef, useState } from 'react'
import { closeTemporarySituation, createTemporarySituation, getTemporarySituation } from '../../services/learnerSuccessApi'

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(date))
}

function errorMessage(error, action) {
  if (error.status === 409 && error.detail) return error.detail
  if (action === 'close' && error.status === 404) return 'Aucune situation temporaire active à clôturer. La fiche a été actualisée.'
  return action === 'create' ? 'Impossible d’enregistrer la situation temporaire. Veuillez réessayer.' : 'Impossible de clôturer la situation temporaire. Veuillez réessayer.'
}

export default function TemporarySituation({ learnerId }) {
  const [data, setData] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [motif, setMotif] = useState('')
  const [note, setNote] = useState('')
  const [feedback, setFeedback] = useState({ success: '', error: '' })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isClosing, setIsClosing] = useState(false)
  const requestId = useRef(0)

  const load = async () => {
    const currentRequestId = ++requestId.current
    setData(null)
    setLoadError(null)
    try {
      const nextData = await getTemporarySituation(learnerId)
      if (currentRequestId === requestId.current) setData(nextData)
    } catch (error) {
      if (currentRequestId === requestId.current) setLoadError(error)
    }
  }

  useEffect(() => { load() }, [learnerId])

  const submit = async (event) => {
    event.preventDefault()
    if (isSubmitting) return
    setFeedback({ success: '', error: '' })
    setIsSubmitting(true)
    try {
      const situation = await createTemporarySituation(learnerId, { motif, note })
      setMotif('')
      setNote('')
      setData((current) => ({ ...(current ?? {}), situation_en_cours: situation }))
      setFeedback({ success: 'Situation temporaire enregistrée avec succès.', error: '' })
      load()
    } catch (error) {
      setFeedback({ success: '', error: errorMessage(error, 'create') })
    } finally { setIsSubmitting(false) }
  }

  const close = async () => {
    if (isClosing || !window.confirm('Clôturer cette situation temporaire ?')) return
    setFeedback({ success: '', error: '' })
    setIsClosing(true)
    try {
      await closeTemporarySituation(learnerId)
      setData((current) => ({ ...(current ?? {}), situation_en_cours: null }))
      setFeedback({ success: 'Situation temporaire clôturée.', error: '' })
      load()
    } catch (error) {
      setFeedback({ success: '', error: errorMessage(error, 'close') })
      if (error.status === 404) load()
    } finally { setIsClosing(false) }
  }

  const active = data?.situation_en_cours
  return (
    <section className="temporary-situation" aria-labelledby="temporary-situation-title">
      <div className="temporary-situation__heading"><div><p className="eyebrow">Contexte connu</p><h2 id="temporary-situation-title">Situation temporaire</h2></div><span className="temporary-situation__marker">Information mentor</span></div>
      {data === null && !loadError && <p className="activity-status">Chargement de la situation temporaire…</p>}
      {loadError && <><p className="activity-status" role="alert">Impossible de charger la situation temporaire.</p><button className="retry-button" type="button" onClick={load}>Réessayer</button></>}
      {active && <div className="temporary-situation__active"><h3>Situation temporaire en cours</h3><p className="temporary-situation__motif">{active.motif}</p>{active.note && <p className="temporary-situation__note">{active.note}</p>}<p className="temporary-situation__date">Signalée le {formatDate(active.date_enregistrement)}</p><button className="temporary-situation__close" type="button" disabled={isClosing} onClick={close}>{isClosing ? 'Clôture…' : 'Clôturer la situation'}</button></div>}
      {data && !active && <form className="temporary-situation__form" onSubmit={submit}><h3>Signaler une situation temporaire</h3><label htmlFor="temporary-situation-motif">Motif</label><input id="temporary-situation-motif" value={motif} onChange={(event) => setMotif(event.target.value)} minLength="2" required disabled={isSubmitting} /><label htmlFor="temporary-situation-note">Note <span className="form-optional">(facultative)</span></label><textarea id="temporary-situation-note" value={note} onChange={(event) => setNote(event.target.value)} rows="3" disabled={isSubmitting} /><button className="intervention-submit" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Enregistrement…' : 'Signaler une situation temporaire'}</button></form>}
      {feedback.success && <p className="form-feedback form-feedback--success" role="status">{feedback.success}</p>}
      {feedback.error && <p className="form-feedback form-feedback--error" role="alert">{feedback.error}</p>}
      {data?.historique?.length > 0 && <details className="temporary-situation__history"><summary>Historique des situations temporaires ({data.historique.length})</summary><ul>{data.historique.map((situation) => <li key={situation.situation_id}><strong>{situation.motif}</strong>{situation.note && <p>{situation.note}</p>}<span>Du {formatDate(situation.date_enregistrement)} au {formatDate(situation.date_cloture)}</span></li>)}</ul></details>}
    </section>
  )
}
