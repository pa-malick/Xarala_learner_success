import { useEffect, useRef, useState } from 'react'
import { closeTemporarySituation, createTemporarySituation, getTemporarySituation } from '../../services/learnerSuccessApi'
import { useToast } from '../../context/ToastContext'

function formatDate(date) {
  return new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(new Date(date))
}

function errorMessage(error, action) {
  if (error.status === 409 && error.detail) return error.detail
  if (error.status === 403) return 'Vous n’avez pas accès à ces données.'
  if (action === 'close' && error.status === 404) return 'Aucune situation temporaire active à clôturer.'
  if (error.status === 422) return 'Le formulaire est invalide. Vérifiez les informations saisies.'
  return action === 'create' ? 'Impossible d’enregistrer la situation temporaire pour le moment.' : 'Impossible de clôturer la situation temporaire pour le moment.'
}

function canRetry(error) {
  return error?.status !== 401 && error?.status !== 403 && error?.status !== 404
}

export default function TemporarySituation({ learnerId, onDataChange }) {
  const { showToast } = useToast()
  const [data, setData] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [motif, setMotif] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isClosing, setIsClosing] = useState(false)
  const [isFormVisible, setIsFormVisible] = useState(false)
  const requestId = useRef(0)

  const load = async () => {
    const currentRequestId = ++requestId.current
    setData(null)
    setLoadError(null)
    try {
      const nextData = await getTemporarySituation(learnerId)
      if (currentRequestId === requestId.current) {
        setData(nextData)
        onDataChange?.(nextData)
      }
    } catch (error) {
      if (currentRequestId === requestId.current) setLoadError(error)
    }
  }

  useEffect(() => { load() }, [learnerId])

  const submit = async (event) => {
    event.preventDefault()
    if (isSubmitting) return
    setError('')
    setIsSubmitting(true)
    try {
      const situation = await createTemporarySituation(learnerId, { motif, note })
      setMotif('')
      setNote('')
      setIsFormVisible(false)
      const nextData = { ...(data ?? {}), situation_en_cours: situation }
      setData(nextData)
      onDataChange?.(nextData)
      showToast({ message: 'Situation temporaire enregistrée.' })
    } catch (error) {
      setError(error.status === 401 ? '' : errorMessage(error, 'create'))
    } finally { setIsSubmitting(false) }
  }

  const close = async () => {
    if (isClosing || !window.confirm('Clôturer cette situation temporaire ?')) return
    setError('')
    setIsClosing(true)
    try {
      const closedSituation = await closeTemporarySituation(learnerId)
      const nextData = {
        ...(data ?? {}),
        situation_en_cours: null,
        historique: (data?.historique ?? []).some((situation) => situation.situation_id === closedSituation.situation_id)
          ? (data?.historique ?? []).map((situation) => situation.situation_id === closedSituation.situation_id ? closedSituation : situation)
          : [...(data?.historique ?? []), closedSituation],
      }
      setData(nextData)
      onDataChange?.(nextData)
      showToast({ message: 'Situation temporaire clôturée.' })
    } catch (error) {
      setError(error.status === 401 ? '' : errorMessage(error, 'close'))
      if (error.status === 404) setData((current) => ({ ...(current ?? {}), situation_en_cours: null }))
    } finally { setIsClosing(false) }
  }

  const active = data?.situation_en_cours
  return (
    <section className="temporary-situation" aria-labelledby="temporary-situation-title">
      <div className="temporary-situation__heading"><div><p className="eyebrow">Contexte connu</p><h2 id="temporary-situation-title">Situation temporaire</h2></div><span className="temporary-situation__marker">Information mentor</span></div>
      {data === null && !loadError && <p className="activity-status">Chargement de la situation temporaire…</p>}
      {loadError?.status !== 401 && loadError && <><p className="activity-status" role="alert">{loadError.status === 403 ? 'Vous n’avez pas accès à ces données.' : loadError.status === 404 ? 'Cette situation temporaire n’est plus disponible.' : 'Impossible de charger ces données pour le moment.'}</p>{canRetry(loadError) && <button className="retry-button" type="button" onClick={load}>Réessayer</button>}</>}
      {active && <div className="temporary-situation__active"><h3>Situation temporaire en cours</h3><p className="temporary-situation__motif">{active.motif}</p>{active.note && <p className="temporary-situation__note">{active.note}</p>}<p className="temporary-situation__date">Signalée le {formatDate(active.date_enregistrement)}</p><button className="temporary-situation__close" type="button" disabled={isClosing} onClick={close}>{isClosing ? 'Clôture…' : 'Clôturer la situation'}</button></div>}
      {data && !active && !isFormVisible && <div className="temporary-situation__empty" role="status"><p>Aucune situation temporaire en cours.</p><button className="button button--secondary temporary-situation__open" type="button" onClick={() => setIsFormVisible(true)}>Signaler une situation temporaire</button></div>}
      {data && !active && isFormVisible && <form className="temporary-situation__form" onSubmit={submit}><div className="temporary-situation__form-heading"><h3>Signaler une situation temporaire</h3><button type="button" className="temporary-situation__cancel" onClick={() => setIsFormVisible(false)} disabled={isSubmitting}>Annuler</button></div><label htmlFor="temporary-situation-motif">Motif</label><input id="temporary-situation-motif" value={motif} onChange={(event) => setMotif(event.target.value)} minLength="2" required disabled={isSubmitting} /><label htmlFor="temporary-situation-note">Note <span className="form-optional">(facultative)</span></label><textarea id="temporary-situation-note" value={note} onChange={(event) => setNote(event.target.value)} rows="3" disabled={isSubmitting} /><button className="intervention-submit" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Enregistrement…' : 'Signaler une situation temporaire'}</button></form>}
      {error && <p className="form-feedback form-feedback--error" role="alert">{error}</p>}
      {data?.historique?.length > 0 && <details className="temporary-situation__history"><summary>Historique des situations temporaires ({data.historique.length})</summary><ul>{data.historique.map((situation) => <li key={situation.situation_id}><strong>{situation.motif}</strong>{situation.note && <p>{situation.note}</p>}<span>Du {formatDate(situation.date_enregistrement)} au {formatDate(situation.date_cloture)}</span></li>)}</ul></details>}
    </section>
  )
}
