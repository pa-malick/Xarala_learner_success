import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import LearnerDetailPage from './LearnerDetailPage'
import { createIntervention, getInterventions, getLearnerById, getRecentActivity, getReengagement } from '../services/learnerSuccessApi'

vi.mock('../services/learnerSuccessApi', () => ({ getLearnerById: vi.fn(), getRecentActivity: vi.fn(), createIntervention: vi.fn(), getInterventions: vi.fn(), getReengagement: vi.fn() }))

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

const activity = {
  periode_debut: '2026-08-12',
  periode_fin: '2026-08-15',
  historique_disponible: true,
  resume: { jours_presents: 4, jours_absents: 0, taux_presence: 100, total_connexions: 1, moyenne_connexions_par_jour: 0.25, jours_avec_connexion: 1, progression_debut: 40.5, progression_fin: 43, progression_gagnee: 2.5 },
  journal: [],
}

const reengagement = { etat: 'aucune_intervention', signaux: [] }

function renderPage() {
  return render(<MemoryRouter initialEntries={['/learner-success/learners/APP1']}><Routes><Route path="/learner-success/learners/:learnerId" element={<LearnerDetailPage />} /></Routes></MemoryRouter>)
}

beforeEach(() => { getInterventions.mockResolvedValue([]) })

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

beforeEach(() => { getReengagement.mockResolvedValue(reengagement) })

describe('LearnerDetailPage', () => {
  it('charge la fiche demandée et affiche les informations et raisons backend', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    renderPage()
    expect(screen.getByText('Chargement de la fiche')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    expect(getLearnerById).toHaveBeenCalledWith('APP1')
    expect(screen.getByText('Dev Web')).toBeInTheDocument()
    expect(screen.getByText('Risque élevé')).toBeInTheDocument()
    expect(screen.getByText('Pourquoi cet apprenant est signalé ?')).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[0].libelle)).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[1].libelle)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Évolution récente' })).toBeInTheDocument()
    expect(getRecentActivity).toHaveBeenCalledWith('APP1')
    expect(getReengagement).toHaveBeenCalledWith('APP1')
    expect(await screen.findByText('100 %')).toBeInTheDocument()
    expect(screen.getByText('Total des connexions')).toBeInTheDocument()
    expect(screen.getByText('0.25')).toBeInTheDocument()
    expect(screen.getByText('43 %')).toBeInTheDocument()
    expect(screen.getByText('+2.5 pts')).toBeInTheDocument()
    expect(screen.getByText(/12 août 2026/)).toBeInTheDocument()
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

  it('affiche un état explicite lorsque l’historique est indisponible', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue({ historique_disponible: false, resume: null, journal: [] })
    renderPage()
    expect(await screen.findByText('Données historiques insuffisantes pour afficher une évolution récente.')).toBeInTheDocument()
  })

  it('conserve la fiche visible si l’activité récente échoue et permet de réessayer', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(activity)
    renderPage()
    expect(await screen.findByText('Impossible de charger l’activité récente.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    expect(await screen.findByText('+2.5 pts')).toBeInTheDocument()
    expect(getRecentActivity).toHaveBeenCalledTimes(2)
  })

  it('enregistre une intervention, réinitialise le formulaire et rafraîchit l’historique', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getInterventions.mockResolvedValueOnce([]).mockResolvedValueOnce([{ intervention_id: 'INT1', type_action: 'appel', date: '2026-08-06T10:00:00Z', auteur: 'papa.malick', note: 'Injoignable' }])
    createIntervention.mockResolvedValue({ intervention_id: 'INT1' })
    renderPage()
    await screen.findByRole('heading', { name: 'Enregistrer une intervention' })
    fireEvent.change(screen.getByLabelText('Type d’intervention'), { target: { value: 'appel' } })
    fireEvent.change(screen.getByLabelText(/Note/), { target: { value: 'Injoignable' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer l’intervention' }))
    expect(await screen.findByText('Intervention enregistrée avec succès.')).toBeInTheDocument()
    expect(createIntervention).toHaveBeenCalledWith('APP1', 'papa.malick', { type_action: 'appel', note: 'Injoignable' })
    expect(screen.getByLabelText('Type d’intervention')).toHaveValue('')
    expect(screen.getByLabelText(/Note/)).toHaveValue('')
    expect(await screen.findByText(/6 août 2026 à 10:00/)).toBeInTheDocument()
    expect(screen.getByText('papa.malick', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('Injoignable')).toBeInTheDocument()
  })

  it('conserve les données saisies si la création échoue', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    createIntervention.mockRejectedValue({ status: 422 })
    renderPage()
    await screen.findByRole('heading', { name: 'Enregistrer une intervention' })
    fireEvent.change(screen.getByLabelText('Type d’intervention'), { target: { value: 'entretien' } })
    fireEvent.change(screen.getByLabelText(/Note/), { target: { value: 'À rappeler' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer l’intervention' }))
    expect(await screen.findByText(/formulaire est invalide/)).toBeInTheDocument()
    expect(screen.getByLabelText('Type d’intervention')).toHaveValue('entretien')
    expect(screen.getByLabelText(/Note/)).toHaveValue('À rappeler')
  })
})
