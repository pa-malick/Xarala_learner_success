import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import LearnerDetailPage from './LearnerDetailPage'
import { AuthProvider } from '../auth/AuthProvider'
import { ToastProvider } from '../context/ToastContext'
import { closeTemporarySituation, createIntervention, createTemporarySituation, getInterventions, getLearnerById, getRecentActivity, getReengagement, getTemporarySituation } from '../services/learnerSuccessApi'

vi.mock('../services/learnerSuccessApi', () => ({ getLearnerById: vi.fn(), getRecentActivity: vi.fn(), createIntervention: vi.fn(), getInterventions: vi.fn(), getReengagement: vi.fn(), getTemporarySituation: vi.fn(), createTemporarySituation: vi.fn(), closeTemporarySituation: vi.fn(), getCurrentMentor: vi.fn(), login: vi.fn(), logout: vi.fn() }))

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

// L'en-tete lit la session : sans le fournisseur, la page ne peut pas rendre.
// Aucun jeton n'est stocke ici, donc AuthProvider demarre anonyme et
// n'appelle pas le serveur.
function renderPage(entry = '/learner-success/learners/APP1') {
  return render(<ToastProvider><AuthProvider><MemoryRouter initialEntries={[entry]}><Routes><Route path="/learner-success/learners/:learnerId" element={<LearnerDetailPage />} /></Routes></MemoryRouter></AuthProvider></ToastProvider>)
}

async function openTemporarySituationForm() {
  fireEvent.click(await screen.findByRole('button', { name: 'Signaler une situation temporaire' }))
  return screen.findByRole('heading', { name: 'Signaler une situation temporaire' })
}

beforeEach(() => { getInterventions.mockResolvedValue([]) })

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

beforeEach(() => { getReengagement.mockResolvedValue(reengagement) })
beforeEach(() => { getTemporarySituation.mockResolvedValue({ situation_en_cours: null, historique: [] }) })

describe('LearnerDetailPage', () => {
  it('charge la fiche demandée et affiche les informations et raisons backend', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    renderPage()
    expect(screen.getByText('Chargement de la fiche')).toBeInTheDocument()
    expect(await screen.findByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    expect(getLearnerById).toHaveBeenCalledWith('APP1')
    expect(screen.getByText('Dev Web')).toBeInTheDocument()
    expect(screen.getByText('APP1')).toBeInTheDocument()
    expect(screen.getByText('Risque élevé')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Résumé décisionnel' })).toBeInTheDocument()
    expect(screen.getByText('Pourquoi cet apprenant est signalé ?')).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[0].libelle)).toBeInTheDocument()
    expect(screen.getByText(learner.reasons[1].libelle)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Évolution récente' })).toBeInTheDocument()
    await waitFor(() => expect(getRecentActivity).toHaveBeenCalledWith('APP1'))
    await waitFor(() => expect(getReengagement).toHaveBeenCalledWith('APP1'))
    expect(await screen.findByText('100 %')).toBeInTheDocument()
    expect(screen.getByText('Total des connexions')).toBeInTheDocument()
    expect(screen.getByText('0.25')).toBeInTheDocument()
    expect(screen.getByText('43 %')).toBeInTheDocument()
    expect(screen.getByText('+2.5 pts')).toBeInTheDocument()
    expect(screen.getByText(/12 août 2026/)).toBeInTheDocument()
    expect(screen.getByText('Signaux de vigilance')).toBeInTheDocument()
    expect(screen.getByText('Contexte connu')).toBeInTheDocument()
    expect(screen.getByText('Suivi mentor')).toBeInTheDocument()
    expect(screen.getByText('Impact du suivi')).toBeInTheDocument()
    expect(screen.queryByText(/Étape\s+\d/i)).not.toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Signaler une situation temporaire' })).toHaveClass('button', 'button--secondary')
    const sectionTitles = screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent)
    expect(sectionTitles).toEqual(expect.arrayContaining(['Résumé décisionnel', 'Pourquoi cet apprenant est signalé ?', 'Situation temporaire', 'Enregistrer une intervention', 'Après l’intervention', 'Évolution récente', 'Historique des interventions']))
    expect(sectionTitles.indexOf('Pourquoi cet apprenant est signalé ?')).toBeGreaterThan(sectionTitles.indexOf('Résumé décisionnel'))
    expect(sectionTitles.indexOf('Situation temporaire')).toBeGreaterThan(sectionTitles.indexOf('Pourquoi cet apprenant est signalé ?'))
    expect(sectionTitles.indexOf('Enregistrer une intervention')).toBeGreaterThan(sectionTitles.indexOf('Situation temporaire'))
    expect(sectionTitles.indexOf('Après l’intervention')).toBeGreaterThan(sectionTitles.indexOf('Enregistrer une intervention'))
    expect(sectionTitles.indexOf('Évolution récente')).toBeGreaterThan(sectionTitles.indexOf('Après l’intervention'))
    expect(sectionTitles.indexOf('Historique des interventions')).toBeGreaterThan(sectionTitles.indexOf('Évolution récente'))
  })

  it('affiche une erreur API et permet de réessayer', async () => {
    getLearnerById.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(learner)
    renderPage()
    expect(await screen.findByText('Impossible de charger la fiche')).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    await waitFor(() => expect(screen.getByText('Moussa Ndiaye')).toBeInTheDocument())
    expect(getLearnerById).toHaveBeenCalledTimes(2)
  })

  it('affiche un refus explicite pour un apprenant hors de ses cohortes', async () => {
    // Le serveur repond 403 : reessayer echouerait toujours, on ne le propose
    // donc pas. Le message dit la vraie raison plutot qu'une panne imaginaire.
    getLearnerById.mockRejectedValue({ status: 403 })
    renderPage()
    expect(await screen.findByText('Accès refusé')).toBeInTheDocument()
    expect(screen.getByText('Vous n’avez pas accès à cet apprenant avec votre compte actuel.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Réessayer' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Retour à Learner Success' })).toHaveAttribute('href', '/learner-success')
  })

  it('affiche un état dédié lorsque l’apprenant est inconnu', async () => {
    getLearnerById.mockRejectedValue({ status: 404 })
    renderPage()
    expect(await screen.findByText('Apprenant introuvable')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Retour à Learner Success' })).toHaveAttribute('href', '/learner-success')
  })

  it('retourne au dashboard avec son contexte lorsqu’il est ouvert depuis la liste', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    renderPage({ pathname: '/learner-success/learners/APP1', state: { from: { pathname: '/learner-success', search: '?risque=rouge&tri=absences' }, scrollY: 480 } })

    expect(await screen.findByRole('link', { name: /retour au suivi des apprenants/i })).toHaveAttribute('href', '/learner-success?risque=rouge&tri=absences')
  })

  it('affiche un état explicite lorsque l’historique est indisponible', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue({ historique_disponible: false, resume: null, journal: [] })
    renderPage()
    expect(await screen.findByText('Données historiques insuffisantes pour afficher une évolution récente.')).toBeInTheDocument()
  })

  it('affiche un état vide lorsque aucune intervention n’est encore enregistrée', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getInterventions.mockResolvedValue([])
    renderPage()
    expect(await screen.findByText('Aucune intervention enregistrée pour cet apprenant.')).toBeInTheDocument()
    expect(screen.getByText('Les prochaines actions du mentor apparaîtront ici.')).toBeInTheDocument()
  })

  it('conserve la fiche visible si l’activité récente échoue et permet de réessayer', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(activity)
    renderPage()
    expect(await screen.findByText('Impossible de charger ces données pour le moment.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    expect(await screen.findByText('+2.5 pts')).toBeInTheDocument()
    expect(getRecentActivity).toHaveBeenCalledTimes(2)
  })

  it('garde la fiche visible et n’offre pas de réessai lorsqu’une sous-section répond 403', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockRejectedValue({ status: 403 })
    renderPage()
    expect(await screen.findByText('Vous n’avez pas accès à ces données.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Moussa Ndiaye' })).toBeInTheDocument()
    const activitySection = screen.getByRole('heading', { name: 'Évolution récente' }).closest('section')
    expect(within(activitySection).queryByRole('button', { name: 'Réessayer' })).not.toBeInTheDocument()
  })

  it('enregistre une intervention, réinitialise le formulaire et rafraîchit l’historique', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getInterventions.mockResolvedValueOnce([]).mockResolvedValueOnce([{ intervention_id: 'INT1', type_action: 'appel', date: '2026-08-06T10:00:00Z', auteur: 'papa.malick', cause: 'technique', note: 'Injoignable' }])
    createIntervention.mockResolvedValue({ intervention_id: 'INT1' })
    renderPage()
    await screen.findByRole('heading', { name: 'Enregistrer une intervention' })
    fireEvent.change(screen.getByLabelText('Type d’intervention'), { target: { value: 'appel' } })
    fireEvent.change(screen.getByLabelText(/Cause identifiée/), { target: { value: 'technique' } })
    fireEvent.change(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/), { target: { value: 'Injoignable' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer l’intervention' }))
    expect(await screen.findByText('Intervention enregistrée.')).toHaveAttribute('class', 'toast__message')
    expect(screen.getAllByText('Intervention enregistrée.')).toHaveLength(1)
    expect(screen.queryByText('Intervention enregistrée avec succès.')).not.toBeInTheDocument()
    // L'auteur ne fait plus partie de l'appel : le serveur le lit dans le jeton.
    expect(createIntervention).toHaveBeenCalledWith('APP1', { type_action: 'appel', cause: 'technique', note: 'Injoignable' })
    expect(screen.getByLabelText('Type d’intervention')).toHaveValue('')
    expect(screen.getByLabelText(/Cause identifiée/)).toHaveValue('')
    expect(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/)).toHaveValue('')
    expect(await screen.findByText(/6 août 2026 à 10:00/)).toBeInTheDocument()
    expect(screen.getByText('papa.malick', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('Cause : Technique')).toBeInTheDocument()
    expect(screen.getByText('Note : Injoignable')).toBeInTheDocument()
  })

  it('propose les six causes MVP et conserve cause et note après une erreur 422', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    createIntervention.mockRejectedValue({ status: 422 })
    renderPage()
    await screen.findByRole('heading', { name: 'Enregistrer une intervention' })
    const causeSelect = screen.getByLabelText(/Cause identifiée/)
    expect(within(causeSelect).getAllByRole('option')).toHaveLength(7)
    expect(within(causeSelect).getByRole('option', { name: 'Financière' })).toHaveValue('financiere')
    expect(within(causeSelect).getByRole('option', { name: 'Technique' })).toHaveValue('technique')
    expect(within(causeSelect).getByRole('option', { name: 'Personnelle' })).toHaveValue('personnelle')
    expect(within(causeSelect).getByRole('option', { name: 'Familiale' })).toHaveValue('familiale')
    expect(within(causeSelect).getByRole('option', { name: 'Motivationnelle' })).toHaveValue('motivationnelle')
    expect(within(causeSelect).getByRole('option', { name: 'Autre' })).toHaveValue('autre')
    fireEvent.change(screen.getByLabelText('Type d’intervention'), { target: { value: 'entretien' } })
    fireEvent.change(causeSelect, { target: { value: 'financiere' } })
    fireEvent.change(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/), { target: { value: 'À rappeler' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer l’intervention' }))
    expect(await screen.findByText(/formulaire est invalide/)).toBeInTheDocument()
    expect(screen.queryByText('Intervention enregistrée.')).not.toBeInTheDocument()
    expect(causeSelect).toHaveValue('financiere')
    expect(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/)).toHaveValue('À rappeler')
  })

  it('n’affiche ni ligne de cause ni ligne de note lorsque ces valeurs sont nulles', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getInterventions.mockResolvedValue([{ intervention_id: 'INT1', type_action: 'appel', date: '2026-08-06T10:00:00Z', auteur: 'papa.malick', cause: null, note: null }])
    renderPage()
    await screen.findByText(/6 août 2026 à 10:00/)
    expect(screen.queryByText(/^Cause\s*:/)).not.toBeInTheDocument()
    expect(screen.queryByText(/^Note\s*:/)).not.toBeInTheDocument()
  })

  it('conserve les données saisies si la création échoue', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    createIntervention.mockRejectedValue({ status: 422 })
    renderPage()
    await screen.findByRole('heading', { name: 'Enregistrer une intervention' })
    fireEvent.change(screen.getByLabelText('Type d’intervention'), { target: { value: 'entretien' } })
    fireEvent.change(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/), { target: { value: 'À rappeler' } })
    fireEvent.click(screen.getByRole('button', { name: 'Enregistrer l’intervention' }))
    expect(await screen.findByText(/formulaire est invalide/)).toBeInTheDocument()
    expect(screen.getByLabelText('Type d’intervention')).toHaveValue('entretien')
    expect(within(screen.getByRole('heading', { name: 'Enregistrer une intervention' }).closest('section')).getByLabelText(/Note/)).toHaveValue('À rappeler')
  })

  it('signale une situation temporaire et garde le niveau de risque visible', async () => {
    const situation = { situation_id: 'SIT1', motif: 'Panne de machine', note: 'PC en réparation', date_enregistrement: '2026-08-15T02:53:48Z', en_cours: true }
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    createTemporarySituation.mockResolvedValue(situation)
    getTemporarySituation.mockResolvedValue({ situation_en_cours: null, historique: [] })
    renderPage()
    await openTemporarySituationForm()
    fireEvent.change(screen.getByLabelText('Motif'), { target: { value: 'Panne de machine' } })
    fireEvent.change(within(screen.getByRole('heading', { name: 'Signaler une situation temporaire' }).closest('form')).getByLabelText(/Note/), { target: { value: 'PC en réparation' } })
    fireEvent.click(screen.getByRole('button', { name: 'Signaler une situation temporaire' }))
    expect((await screen.findAllByText('Situation temporaire en cours')).length).toBeGreaterThan(0)
    expect(createTemporarySituation).toHaveBeenCalledWith('APP1', { motif: 'Panne de machine', note: 'PC en réparation' })
    expect(screen.getByText('PC en réparation')).toBeInTheDocument()
    expect(screen.getByText('Risque élevé')).toBeInTheDocument()
    expect(screen.getByText('Information mentor')).toBeInTheDocument()
    expect(getTemporarySituation).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Situation temporaire enregistrée.')).toHaveAttribute('class', 'toast__message')
    expect(screen.getAllByText('Situation temporaire enregistrée.')).toHaveLength(1)
    expect(screen.queryByText('Situation temporaire enregistrée avec succès.')).not.toBeInTheDocument()
  })

  it('clôture la situation temporaire sans masquer le risque', async () => {
    const situation = { situation_id: 'SIT1', motif: 'Déplacement temporaire', date_enregistrement: '2026-08-15T02:53:48Z', en_cours: true }
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getTemporarySituation.mockResolvedValue({ situation_en_cours: situation, historique: [] })
    closeTemporarySituation.mockResolvedValue({ ...situation, date_cloture: '2026-08-16T02:53:48Z', en_cours: false })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderPage()
    await screen.findByRole('button', { name: 'Clôturer la situation' })
    fireEvent.click(screen.getByRole('button', { name: 'Clôturer la situation' }))
    expect(await screen.findByRole('button', { name: 'Signaler une situation temporaire' })).toBeInTheDocument()
    expect(closeTemporarySituation).toHaveBeenCalledWith('APP1')
    expect(screen.getByText('Risque élevé')).toBeInTheDocument()
    expect(getTemporarySituation).toHaveBeenCalledTimes(1)
    expect(screen.getByText('Situation temporaire clôturée.')).toHaveAttribute('class', 'toast__message')
    expect(screen.getAllByText('Situation temporaire clôturée.')).toHaveLength(1)
  })

  it('affiche le détail backend lors d’un conflit de création', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    createTemporarySituation.mockRejectedValue({ status: 409, detail: 'Une situation temporaire est déjà ouverte.' })
    renderPage()
    await openTemporarySituationForm()
    fireEvent.change(screen.getByLabelText('Motif'), { target: { value: 'Panne de machine' } })
    fireEvent.click(screen.getByRole('button', { name: 'Signaler une situation temporaire' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Une situation temporaire est déjà ouverte.')
    expect(screen.queryByText('Situation temporaire enregistrée.')).not.toBeInTheDocument()
  })

  it('gère un 404 à la clôture localement, sans relecture supplémentaire', async () => {
    const situation = { situation_id: 'SIT1', motif: 'Déplacement temporaire', date_enregistrement: '2026-08-15T02:53:48Z', en_cours: true }
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getTemporarySituation.mockResolvedValue({ situation_en_cours: situation, historique: [] })
    closeTemporarySituation.mockRejectedValue({ status: 404 })
    vi.spyOn(window, 'confirm').mockReturnValue(true)
    renderPage()
    await screen.findByRole('button', { name: 'Clôturer la situation' })
    fireEvent.click(screen.getByRole('button', { name: 'Clôturer la situation' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Aucune situation temporaire active à clôturer.')
    expect(await screen.findByRole('button', { name: 'Signaler une situation temporaire' })).toBeInTheDocument()
    expect(getTemporarySituation).toHaveBeenCalledTimes(1)
    expect(screen.queryByText('Situation temporaire clôturée.')).not.toBeInTheDocument()
  })

  it('empêche une double soumission de situation temporaire', async () => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    let resolveCreation
    createTemporarySituation.mockImplementation(() => new Promise((resolve) => { resolveCreation = resolve }))
    renderPage()
    await openTemporarySituationForm()
    fireEvent.change(screen.getByLabelText('Motif'), { target: { value: 'Panne de machine' } })
    const submitButton = screen.getByRole('button', { name: 'Signaler une situation temporaire' })
    fireEvent.click(submitButton)
    fireEvent.click(submitButton)
    expect(createTemporarySituation).toHaveBeenCalledTimes(1)
    resolveCreation({ situation_id: 'SIT1', motif: 'Panne de machine', date_enregistrement: '2026-08-15T02:53:48Z', en_cours: true })
    expect(await screen.findByText('Situation temporaire enregistrée.')).toBeInTheDocument()
    expect(screen.getAllByText('Situation temporaire enregistrée.')).toHaveLength(1)
  })

  it('synthétise le risque, la situation, la dernière intervention et la reprise sans appel supplémentaire', async () => {
    const situation = { situation_id: 'SIT1', motif: 'Panne de machine', date_enregistrement: '2026-09-08T10:00:00Z', en_cours: true }
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getTemporarySituation.mockResolvedValue({ situation_en_cours: situation, historique: [] })
    getInterventions.mockResolvedValue([{ intervention_id: 'INT1', type_action: 'appel', date: '2026-09-08T10:00:00Z', cause: 'technique' }])
    getReengagement.mockResolvedValue({ etat: 'reprise_detectee', signaux: [] })
    renderPage()

    await screen.findAllByText('Panne de machine')
    const summary = screen.getByRole('heading', { name: 'Résumé décisionnel' }).closest('section')
    expect(within(summary).getByText('Inactivité')).toBeInTheDocument()
    expect(within(summary).getByText('Absences')).toBeInTheDocument()
    expect(within(summary).getByText('Situation temporaire en cours')).toBeInTheDocument()
    expect(within(summary).getByText('Panne de machine')).toBeInTheDocument()
    expect((await within(summary).findAllByText((_, element) => element?.textContent === 'Appel — 8 sept. 2026')).length).toBeGreaterThan(0)
    expect(within(summary).getByText('Reprise détectée')).toBeInTheDocument()
    expect(within(summary).getByRole('link', { name: 'Clôturer la situation temporaire' })).toHaveAttribute('href', '#temporary-situation-title')
    await waitFor(() => expect(getRecentActivity).toHaveBeenCalledTimes(1))
    expect(getTemporarySituation).toHaveBeenCalledTimes(1)
    expect(getInterventions).toHaveBeenCalledTimes(1)
    expect(getReengagement).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('heading', { name: 'Pourquoi cet apprenant est signalé ?' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Historique des interventions' })).toBeInTheDocument()
  })

  it.each([
    ['pas_encore_de_reprise', 'Pas encore de reprise'],
    ['donnees_insuffisantes', 'Données insuffisantes'],
    ['aucune_intervention', 'Aucune intervention'],
  ])('affiche l’état compact de réengagement « %s »', async (etat, label) => {
    getLearnerById.mockResolvedValue(learner)
    getRecentActivity.mockResolvedValue(activity)
    getTemporarySituation.mockResolvedValue({ situation_en_cours: null, historique: [] })
    getInterventions.mockResolvedValue([])
    getReengagement.mockResolvedValue({ etat, signaux: [] })
    renderPage()

    const summary = await screen.findByRole('heading', { name: 'Résumé décisionnel' }).then((heading) => heading.closest('section'))
    expect(await within(summary).findByText('Aucune situation temporaire')).toBeInTheDocument()
    expect(within(summary).getByText('Aucune intervention enregistrée')).toBeInTheDocument()
    expect(within(summary).getByText(label)).toBeInTheDocument()
    expect(within(summary).getByRole('link', { name: 'Enregistrer une intervention' })).toHaveAttribute('href', '#intervention-form-title')
  })
})
