import { NavLink } from 'react-router-dom'
import BrandLogo from './BrandLogo'
import { useAuth } from '../../auth/AuthProvider'

function mentorInitials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'M'
}

export default function Sidebar({ isOpen, onClose }) {
  const { mentor, logout } = useAuth()

  const handleLogout = () => {
    onClose()
    logout()
  }

  return (
    <aside id="app-sidebar" className={`app-sidebar${isOpen ? ' app-sidebar--open' : ''}`} aria-label="Navigation principale">
      <div className="app-sidebar__header">
        <BrandLogo />
        <button className="app-sidebar__close button button--ghost" type="button" onClick={onClose} aria-label="Fermer le menu de navigation">×</button>
      </div>
      <nav className="app-sidebar__nav" aria-label="Navigation Learner Success">
        <NavLink className="app-sidebar__link" to="/learner-success" onClick={onClose}>
          <span aria-hidden="true">⌂</span>
          <span>Learner Success</span>
        </NavLink>
      </nav>
      <div className="app-sidebar__footer">
        {mentor && <div className="app-sidebar__mentor">
          <span className="mentor-avatar" aria-hidden="true">{mentorInitials(mentor.nom)}</span>
          <span className="app-sidebar__mentor-copy"><strong>{mentor.nom}</strong><small>Mentor</small></span>
        </div>}
        <button className="app-sidebar__logout button button--secondary" type="button" onClick={handleLogout}>Se déconnecter</button>
      </div>
    </aside>
  )
}
