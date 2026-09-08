import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { AuthProvider, useAuth } from './AuthProvider'
import RequireAuth from './RequireAuth'
import LoginPage from '../pages/LoginPage'
import Header from '../components/layout/Header'
import { ToastProvider } from '../context/ToastContext'
import { getCurrentMentor, login } from '../services/learnerSuccessApi'
import { clearSession, readToken, saveSession } from '../services/session'

vi.mock('../services/learnerSuccessApi', () => ({
  getCurrentMentor: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(() => clearSessionForTest()),
}))

// Le vrai `logout` du service vide le stockage : le mock doit faire pareil,
// sinon la session survivrait a la deconnexion dans les tests.
function clearSessionForTest() {
  globalThis.localStorage.clear()
}

const MENTOR = { mentor_id: 'papa.malick', nom: 'Papa Malick Thioub', cohortes: ['Dev Web - Dakar 2025'] }

// Page protegee minimale : ce qui compte est de savoir si elle s'affiche.
function PageProtegee() {
  return <p>Contenu réservé aux mentors</p>
}

function LogoutControl() {
  const { logout } = useAuth()
  return <button type="button" onClick={logout}>Se déconnecter du test</button>
}

function renderApp(entree = '/learner-success') {
  return render(
    <ToastProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[entree]}>
          <Routes>
            <Route path="/connexion" element={<LoginPage />} />
            <Route path="/learner-success" element={<RequireAuth><PageProtegee /></RequireAuth>} />
            <Route path="/learner-success/learners/:learnerId" element={<RequireAuth><PageProtegee /></RequireAuth>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </ToastProvider>,
  )
}

beforeEach(() => { clearSession() })

afterEach(() => {
  cleanup()
  clearSession()
  vi.resetAllMocks()
})

describe('accès aux pages protégées', () => {
  it('un visiteur sans session est renvoyé vers la connexion', async () => {
    renderApp()
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument()
    expect(screen.queryByText('Contenu réservé aux mentors')).not.toBeInTheDocument()
  })

  it('un jeton stocké et toujours valide ouvre la page directement', async () => {
    saveSession({ token: 'jeton-valide', mentor: MENTOR })
    getCurrentMentor.mockResolvedValue(MENTOR)

    renderApp()
    expect(await screen.findByText('Contenu réservé aux mentors')).toBeInTheDocument()
    expect(getCurrentMentor).toHaveBeenCalled()
  })

  it('un jeton stocké mais expiré ramène à la connexion', async () => {
    saveSession({ token: 'jeton-perime', mentor: MENTOR })
    getCurrentMentor.mockRejectedValue({ status: 401 })

    renderApp()
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument()
  })

  it('un 401 qui invalide la session ramène immédiatement à la connexion', async () => {
    saveSession({ token: 'jeton-valide', mentor: MENTOR })
    getCurrentMentor.mockResolvedValue(MENTOR)

    renderApp()
    await screen.findByText('Contenu réservé aux mentors')
    clearSession()

    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument()
    expect(screen.queryByText('Contenu réservé aux mentors')).not.toBeInTheDocument()
  })

  it('n’affiche ni la page ni la connexion tant que le jeton n’est pas vérifié', async () => {
    saveSession({ token: 'jeton-a-verifier', mentor: MENTOR })
    // Promesse qui ne se resout pas : la verification reste en cours.
    getCurrentMentor.mockReturnValue(new Promise(() => {}))

    renderApp()
    expect(await screen.findByText('Vérification de votre session…')).toBeInTheDocument()
    expect(screen.queryByText('Contenu réservé aux mentors')).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Connexion' })).not.toBeInTheDocument()
  })
})

describe('écran de connexion', () => {
  it('connecte le mentor et l’amène à la page demandée', async () => {
    login.mockImplementation(async () => {
      saveSession({ token: 'jeton-frais', mentor: MENTOR })
      return MENTOR
    })

    renderApp('/learner-success/learners/APP1')
    await screen.findByRole('heading', { name: 'Connexion' })

    fireEvent.change(screen.getByLabelText('Identifiant mentor'), { target: { value: 'papa.malick' } })
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'xarala2026' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))

    // La page d'origine est retrouvee, pas la liste par defaut.
    expect(await screen.findByText('Contenu réservé aux mentors')).toBeInTheDocument()
    expect(login).toHaveBeenCalledWith('papa.malick', 'xarala2026')
    expect(screen.getByRole('status')).toHaveTextContent('Connexion réussie. Bienvenue, Papa Malick Thioub.')
  })

  it('affiche un message clair sur un mot de passe incorrect et vide le champ', async () => {
    login.mockRejectedValue({ status: 401 })

    renderApp()
    await screen.findByRole('heading', { name: 'Connexion' })
    fireEvent.change(screen.getByLabelText('Identifiant mentor'), { target: { value: 'papa.malick' } })
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'faux' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Identifiant ou mot de passe incorrect.')
    // L'identifiant reste, le mot de passe est efface : une seule saisie a refaire.
    expect(screen.getByLabelText('Identifiant mentor')).toHaveValue('papa.malick')
    expect(screen.getByLabelText('Mot de passe')).toHaveValue('')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('distingue un service indisponible d’un refus d’identifiants', async () => {
    login.mockRejectedValue(new Error('offline'))

    renderApp()
    await screen.findByRole('heading', { name: 'Connexion' })
    fireEvent.change(screen.getByLabelText('Identifiant mentor'), { target: { value: 'papa.malick' } })
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'xarala2026' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('La connexion a échoué.')
  })

  it('désactive le formulaire pendant la soumission pour éviter un double envoi', async () => {
    let resolveLogin
    login.mockImplementation(() => new Promise((resolve) => { resolveLogin = resolve }))

    renderApp()
    await screen.findByRole('heading', { name: 'Connexion' })
    fireEvent.change(screen.getByLabelText('Identifiant mentor'), { target: { value: 'papa.malick' } })
    fireEvent.change(screen.getByLabelText('Mot de passe'), { target: { value: 'xarala2026' } })
    fireEvent.click(screen.getByRole('button', { name: 'Se connecter' }))

    expect(screen.getByRole('button', { name: 'Connexion…' })).toBeDisabled()
    expect(screen.getByLabelText('Identifiant mentor')).toBeDisabled()
    expect(screen.getByLabelText('Mot de passe')).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Connexion…' }))
    expect(login).toHaveBeenCalledTimes(1)
    resolveLogin(MENTOR)
  })

  it('le mot de passe n’est jamais affiché en clair', async () => {
    renderApp()
    await screen.findByRole('heading', { name: 'Connexion' })
    expect(screen.getByLabelText('Mot de passe')).toHaveAttribute('type', 'password')
  })
})

describe('en-tête', () => {
  function renderHeader() {
    return render(<ToastProvider><AuthProvider><MemoryRouter><Header /></MemoryRouter></AuthProvider></ToastProvider>)
  }

  it('n’affiche aucun mentor tant que personne n’est connecté', () => {
    renderHeader()
    expect(screen.queryByRole('button', { name: 'Se déconnecter' })).not.toBeInTheDocument()
  })

  it('affiche le mentor connecté et permet de se déconnecter', async () => {
    saveSession({ token: 'jeton-valide', mentor: MENTOR })
    getCurrentMentor.mockResolvedValue(MENTOR)

    renderHeader()
    expect(await screen.findByText('Papa Malick Thioub')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    await waitFor(() => expect(screen.queryByText('Papa Malick Thioub')).not.toBeInTheDocument())
    expect(readToken()).toBeNull()
  })
})

describe('déconnexion', () => {
  it('redirige vers la connexion et conserve le toast global', async () => {
    saveSession({ token: 'jeton-valide', mentor: MENTOR })
    getCurrentMentor.mockResolvedValue(MENTOR)

    render(
      <ToastProvider>
        <AuthProvider>
          <MemoryRouter initialEntries={['/learner-success']}>
            <Routes>
              <Route path="/connexion" element={<LoginPage />} />
              <Route path="/learner-success" element={<RequireAuth><LogoutControl /></RequireAuth>} />
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </ToastProvider>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'Se déconnecter du test' }))
    expect(await screen.findByRole('heading', { name: 'Connexion' })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Vous êtes déconnecté.')
  })
})
