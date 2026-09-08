import BrandLogo from '../layout/BrandLogo'

export default function AuthStatus({ message = 'Vérification de votre session…' }) {
  return (
    <main className="auth-page auth-page--status" aria-labelledby="auth-status-title">
      <section className="auth-status">
        <BrandLogo />
        <span className="auth-status__indicator" aria-hidden="true" />
        <h1 id="auth-status-title">Patientez un instant</h1>
        <p className="activity-status" role="status">{message}</p>
      </section>
    </main>
  )
}
