import { useAuth } from '../../auth/AuthProvider'

export default function Header() {
  const { mentor, isAuthenticated, logout } = useAuth()

  return (
    <header className="app-header">
      <div className="app-header__content">
        <span className="app-header__brand">Squad Djoloff</span>
        <span className="app-header__section">Learner Success</span>
        {isAuthenticated && mentor && (
          <div className="app-header__mentor">
            <span className="app-header__mentor-name">{mentor.nom}</span>
            <button className="app-header__logout" type="button" onClick={logout}>Se déconnecter</button>
          </div>
        )}
      </div>
    </header>
  )
}
