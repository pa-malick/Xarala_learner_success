import { useLocation } from 'react-router-dom'
import { useAuth } from '../../auth/AuthProvider'

function pageTitle(pathname) {
  return pathname.includes('/learners/') ? 'Fiche apprenant' : 'Learner Success'
}

function mentorInitials(name = '') {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase() || 'M'
}

export default function Topbar({ onOpenNavigation, isNavigationOpen }) {
  const { pathname } = useLocation()
  const { mentor } = useAuth()

  return (
    <header className="app-topbar">
      <button className="app-topbar__menu button button--ghost" type="button" onClick={onOpenNavigation} aria-label="Ouvrir le menu de navigation" aria-controls="app-sidebar" aria-expanded={isNavigationOpen}>
        <span aria-hidden="true">☰</span>
      </button>
      <p className="app-topbar__title">{pageTitle(pathname)}</p>
      {mentor && <div className="app-topbar__mentor" aria-label={`Mentor connecté : ${mentor.nom}`}>
        <span className="app-topbar__mentor-name">{mentor.nom}</span>
        <span className="mentor-avatar" aria-hidden="true">{mentorInitials(mentor.nom)}</span>
      </div>}
    </header>
  )
}
