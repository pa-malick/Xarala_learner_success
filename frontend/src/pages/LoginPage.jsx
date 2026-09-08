import { useState } from 'react'
import { Navigate, useLocation, useNavigate } from 'react-router-dom'
import BrandLogo from '../components/layout/BrandLogo'
import AuthStatus from '../components/auth/AuthStatus'
import { useAuth } from '../auth/AuthProvider'

function errorMessage(error) {
  if (error.status === 401 && typeof error.detail === 'string' && error.detail.trim()) return error.detail
  if (error.status === 401) return 'Identifiant ou mot de passe incorrect.'
  return 'La connexion a échoué. Vérifiez que le service est disponible, puis réessayez.'
}

export default function LoginPage() {
  const { isAuthenticated, isChecking, login } = useAuth()
  const [mentorId, setMentorId] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()

  // La page d'origine, quand la garde de route a redirige ici.
  const destination = location.state?.from?.pathname ?? '/learner-success'

  const submit = async (event) => {
    event.preventDefault()
    if (isSubmitting) return
    setError('')
    setIsSubmitting(true)
    try {
      await login(mentorId.trim(), password)
      navigate(destination, { replace: true })
    } catch (requestError) {
      // Le mot de passe est efface, l'identifiant reste : on ne fait pas
      // ressaisir les deux quand un seul est en cause.
      setPassword('')
      setError(errorMessage(requestError))
    } finally {
      setIsSubmitting(false)
    }
  }

  if (isChecking) return <AuthStatus />
  if (isAuthenticated) return <Navigate to={destination} replace />

  return (
    <main className="auth-page">
      <section className="login" aria-labelledby="login-title">
        <BrandLogo />
        <div className="login__intro">
          <p className="eyebrow">Learner Success</p>
          <h1 id="login-title">Connexion</h1>
          <p>Accédez à l’espace de suivi de vos apprenants et de vos cohortes.</p>
        </div>
        <form className="login-form" onSubmit={submit}>
          <div className="login-form__field">
            <label htmlFor="login-mentor">Identifiant mentor</label>
            <input id="login-mentor" name="mentor_id" type="text" autoComplete="username" value={mentorId} onChange={(event) => setMentorId(event.target.value)} required disabled={isSubmitting} aria-invalid={error ? 'true' : undefined} aria-describedby={error ? 'login-error' : undefined} />
          </div>
          <div className="login-form__field">
            <label htmlFor="login-password">Mot de passe</label>
            <input id="login-password" name="mot_de_passe" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required disabled={isSubmitting} aria-invalid={error ? 'true' : undefined} aria-describedby={error ? 'login-error' : undefined} />
          </div>
          {error && <p id="login-error" className="form-feedback form-feedback--error" role="alert">{error}</p>}
          <button className="button button--primary login-form__submit" type="submit" disabled={isSubmitting}>{isSubmitting ? 'Connexion…' : 'Se connecter'}</button>
        </form>
      </section>
    </main>
  )
}
