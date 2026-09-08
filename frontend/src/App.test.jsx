import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'

vi.mock('./auth/RequireAuth', () => ({ default: ({ children }) => children }))
vi.mock('./auth/AuthProvider', () => ({ useAuth: () => ({ mentor: { nom: 'Awa Ndiaye' }, logout: vi.fn() }) }))
vi.mock('./pages/LoginPage', () => ({ default: () => <h1>Connexion publique</h1> }))
vi.mock('./pages/LearnerSuccessPage', () => ({ default: () => <p>Dashboard protégé</p> }))
vi.mock('./pages/LearnerDetailPage', () => ({ default: () => <p>Fiche protégée</p> }))

function renderApp(path) {
  return render(<MemoryRouter initialEntries={[path]}><App /></MemoryRouter>)
}

afterEach(cleanup)

describe('routing du layout', () => {
  it('applique le layout aux routes Learner Success protégées', () => {
    renderApp('/learner-success')
    expect(screen.getByText('Dashboard protégé')).toBeInTheDocument()
    expect(document.querySelector('.app-layout')).toBeInTheDocument()
  })

  it('applique aussi le layout à la fiche apprenant protégée', () => {
    renderApp('/learner-success/learners/APP1')
    expect(screen.getByText('Fiche protégée')).toBeInTheDocument()
    expect(document.querySelector('.app-layout')).toBeInTheDocument()
  })

  it('laisse la connexion hors du layout protégé', () => {
    renderApp('/connexion')
    expect(screen.getByRole('heading', { name: 'Connexion publique' })).toBeInTheDocument()
    expect(document.querySelector('.app-layout')).not.toBeInTheDocument()
  })
})
