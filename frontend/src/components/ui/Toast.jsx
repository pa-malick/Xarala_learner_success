import { useEffect } from 'react'

export default function Toast({ id, message, onDismiss, duration }) {
  useEffect(() => {
    const timeout = window.setTimeout(() => onDismiss(id), duration)
    return () => window.clearTimeout(timeout)
  }, [duration, id, onDismiss])

  return (
    <div className="toast toast--success" role="status" aria-live="polite">
      <span className="toast__icon" aria-hidden="true">✓</span>
      <p className="toast__message">{message}</p>
      <button className="toast__close" type="button" onClick={() => onDismiss(id)} aria-label="Fermer la notification">
        <span aria-hidden="true">×</span>
      </button>
    </div>
  )
}
