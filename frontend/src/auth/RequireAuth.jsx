import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from './AuthProvider'
import AuthStatus from '../components/auth/AuthStatus'

export default function RequireAuth({ children }) {
  const { isAuthenticated, isChecking } = useAuth()
  const location = useLocation()

  // Tant que le jeton stocke n'a pas ete verifie, on n'affiche ni la page ni
  // l'ecran de connexion : les deux seraient faux.
  if (isChecking) return <AuthStatus />

  // `state` retient la page demandee : apres connexion, le mentor y revient
  // directement au lieu d'atterrir sur la liste.
  if (!isAuthenticated) return <Navigate to="/connexion" state={{ from: location }} replace />

  return children
}
