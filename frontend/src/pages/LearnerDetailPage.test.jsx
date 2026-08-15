import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import LearnerDetailPage from './LearnerDetailPage'
import { getLearnerById } from '../services/learnerSuccessApi'

vi.mock('../services/learnerSuccessApi', () => ({ getLearnerById: vi.fn() }))

const learner = {
  id: 'APP1',
  name: 'Moussa Ndiaye',
  cohort: 'Dev Web',
  riskLevel: 'rouge',
  reasons: [
    { code: 'absences_elevees', libelle: '3 absences sur les 30 derniers jours (seuil critique : 3)', niveau: 'rouge' },
    { code: 'inactivite_prolongee', libelle: '8 jours sans connexion (seuil critique : 7)', niveau: 'rouge' },
  ],
}

function renderPage() {
  return render(<MemoryRouter initialEntries={['/learner-success/learners/APP1']}><Routes><Route path="/learner-success/learners/:learnerId" element={<LearnerDetailPage />} /></Routes></MemoryRouter>)
}

afterEach(() => vi.resetAllMocks())

describe('LearnerDetailPage', () => {
  it('charge la fiche demandée et affiche les informations et raisons backend', async () => {
    getLearnerById.mockResolvedValue(learner)
    renderPage()
    expect(screen.getByText('Chargement de la fiche')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    expect(getLearnerById).toHaveBeenCalledWith('APP1')
    expect(screen.getByText('Dev Web')).toBeInTheDocument()
    expect(screen.getByText('Risque élevé')).toBeInTheDocument()
    expect(screen.getByText('Pourquoi cet apprenant est signalé ?')).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[0].libelle)).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[1].libelle)).toBeInTheDocument()
  })

  it('affiche une erreur API et permet de réessayer', async () => {
    getLearnerById.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(learner)
    renderPage()
    expect(await screen.findByText('Impossible de charger la fiche')).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    await waitFor(() => expect(screen.getByText('Moussa Ndiaye')).toBeInTheDocument())
    expect(getLearnerById).toHaveBeenCalledTimes(2)
  })

  it('affiche un état dédié lorsque l’apprenant est inconnu', async () => {
    getLearnerById.mockRejectedValue({ status: 404 })
    renderPage()
    expect(await screen.findByText('Apprenant introuvable')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Retour à Learner Success' })).toHaveAttribute('href', '/learner-success')
  })
})
