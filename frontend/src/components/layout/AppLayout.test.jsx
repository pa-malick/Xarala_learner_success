import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import AppLayout from './AppLayout'

const auth = vi.hoisted(() => ({ logout: vi.fn() }))

vi.mock('../../auth/AuthProvider', () => ({
  useAuth: () => ({ mentor: { nom: 'Awa Ndiaye' }, logout: auth.logout }),
}))

function renderLayout(path = '/learner-success') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/learner-success" element={<p>Tableau de bord</p>} />
          <Route path="/learner-success/learners/:learnerId" element={<p>Fiche test</p>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

afterEach(() => {
  cleanup()
  auth.logout.mockClear()
})

describe('AppLayout', () => {
  it('affiche la navigation, le mentor de session et le lien actif', () => {
    renderLayout()
    const navigation = screen.getByRole('complementary', { name: 'Navigation principale' })
    expect(navigation).toBeInTheDocument()
    expect(screen.getAllByText('Awa Ndiaye')).toHaveLength(2)
    expect(screen.getByRole('link', { name: 'Learner Success' })).toHaveAttribute('aria-current', 'page')
  })

  it('ouvre et ferme le menu mobile, puis réutilise la déconnexion de session', () => {
    renderLayout('/learner-success/learners/APP1')
    const menuButton = screen.getByRole('button', { name: 'Ouvrir le menu de navigation' })
    fireEvent.click(menuButton)
    const navigation = screen.getByRole('complementary', { name: 'Navigation principale' })
    expect(navigation).toHaveClass('app-sidebar--open')
    expect(menuButton).toHaveAttribute('aria-expanded', 'true')
    fireEvent.click(within(navigation).getByRole('button', { name: 'Fermer le menu de navigation' }))
    expect(navigation).not.toHaveClass('app-sidebar--open')
    fireEvent.click(within(navigation).getByRole('button', { name: 'Se déconnecter' }))
    expect(auth.logout).toHaveBeenCalledTimes(1)
  })
})
