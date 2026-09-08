import { Link } from 'react-router-dom'

export default function AccessDeniedState({ backTo = '/learner-success', backState }) {
  return (
    <section className="empty-state access-denied-state" role="alert" aria-labelledby="access-denied-title">
      <span className="access-denied-state__icon" aria-hidden="true">!</span>
      <div>
        <p className="eyebrow">Accès limité</p>
        <h2 id="access-denied-title">Accès refusé</h2>
        <p>Vous n’avez pas accès à cet apprenant avec votre compte actuel.</p>
        <Link className="button button--secondary" to={backTo} state={backState}>Retour à Learner Success</Link>
      </div>
    </section>
  )
}
