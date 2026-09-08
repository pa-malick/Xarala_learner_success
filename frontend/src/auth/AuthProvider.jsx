import { createContext, useContext, useEffect, useState } from 'react'
import { getCurrentMentor, login as loginRequest, logout as logoutRequest } from '../services/learnerSuccessApi'
import { onSessionCleared, readMentor, readToken } from '../services/session'
import { useToast } from '../context/ToastContext'

const AuthContext = createContext(null)

// Trois etats, et pas seulement « connecte ou non » : au premier rendu on ne
// sait pas encore si le jeton stocke est toujours valide. Sans cet etat
// intermediaire, l'application afficherait brievement l'ecran de connexion a
// un mentor deja connecte, a chaque rafraichissement de page.
const CHECKING = 'checking'

export function AuthProvider({ children }) {
  const { showToast } = useToast()
  const [mentor, setMentor] = useState(() => (readToken() ? readMentor() : null))
  const [status, setStatus] = useState(() => (readToken() ? CHECKING : 'anonymous'))

  useEffect(() => {
    if (status !== CHECKING) return
    let cancelled = false

    // On demande au serveur ce que vaut le jeton stocke : lui seul sait s'il
    // est expire. En cas de refus, le service a deja vide la session.
    getCurrentMentor()
      .then((profile) => { if (!cancelled) { setMentor(profile); setStatus('authenticated') } })
      .catch(() => { if (!cancelled) { setMentor(null); setStatus('anonymous') } })

    return () => { cancelled = true }
  }, [status])

  useEffect(() => onSessionCleared(() => {
    setMentor(null)
    setStatus('anonymous')
  }), [])

  const login = async (mentorId, password) => {
    const profile = await loginRequest(mentorId, password)
    setMentor(profile)
    setStatus('authenticated')
    const mentorName = profile?.nom?.trim()
    showToast({ message: mentorName ? `Connexion réussie. Bienvenue, ${mentorName}.` : 'Connexion réussie.' })
    return profile
  }

  const logout = () => {
    logoutRequest()
    setMentor(null)
    setStatus('anonymous')
    showToast({ message: 'Vous êtes déconnecté.' })
  }

  return (
    <AuthContext.Provider value={{ mentor, isChecking: status === CHECKING, isAuthenticated: status === 'authenticated', login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (value === null) throw new Error('useAuth doit être utilisé à l’intérieur de <AuthProvider>')
  return value
}
