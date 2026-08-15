import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import LearnerSuccessPage from './LearnerSuccessPage'
import { getLearners } from '../services/learnerSuccessApi'

vi.mock('../services/learnerSuccessApi', () => ({ getLearners: vi.fn() }))

const dashboard = {
  dateReference: '2026-08-15',
  summary: { red: 1, orange: 1, total: 3 },
  learners: [
    { id: 'APP1', name: 'Moussa Ndiaye', cohort: 'Dev Web', absences: 3, daysSinceLastConnection: 4, progress: 43, riskLevel: 'rouge' },
    { id: 'APP2', name: 'Awa Fall', cohort: 'Dev Web', absences: 1, daysSinceLastConnection: 2, progress: 65, riskLevel: 'orange' },
  ],
}

function renderPage() { return render(<MemoryRouter><LearnerSuccessPage /></MemoryRouter>) }

afterEach(() => vi.resetAllMocks())

describe('LearnerSuccessPage', () => {
  it('affiche le niveau de risque et les apprenants dans l’ordre fourni par le service', async () => {
    getLearners.mockResolvedValue(dashboard)
    renderPage()
    await screen.findByText('Moussa Ndiaye')
    expect(screen.getAllByText('Risque élevé')).not.toHaveLength(0)
    expect(screen.getAllByText('Risque modéré')).not.toHaveLength(0)
    const cards = document.querySelectorAll('.learner-card')
    expect(cards[0]).toHaveTextContent('Moussa Ndiaye')
    expect(cards[1]).toHaveTextContent('Awa Fall')
    expect(screen.getByRole('link', { name: /ouvrir la fiche de moussa ndiaye/i })).toHaveAttribute('href', '/learner-success/learners/APP1')
  })

  it('affiche un état vide explicite', async () => {
    getLearners.mockResolvedValue({ ...dashboard, learners: [] })
    renderPage()
    expect(await screen.findByText('Aucun apprenant à prioriser')).toBeInTheDocument()
    expect(screen.getByText('Aucun apprenant ne nécessite une attention particulière pour le moment.')).toBeInTheDocument()
  })

  it('affiche une erreur et permet de réessayer', async () => {
    getLearners.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(dashboard)
    renderPage()
    expect(await screen.findByText('Impossible de charger le suivi')).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    await waitFor(() => expect(screen.getByText('Moussa Ndiaye')).toBeInTheDocument())
    expect(getLearners).toHaveBeenCalledTimes(2)
  })
})
