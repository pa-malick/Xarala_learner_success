import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import LearnerSuccessPage from './LearnerSuccessPage'
import { AuthProvider } from '../auth/AuthProvider'
import { ToastProvider } from '../context/ToastContext'
import { getAlerts, getCohorts, getLearners, getLearnersByCohort } from '../services/learnerSuccessApi'

vi.mock('../services/learnerSuccessApi', () => ({ getAlerts: vi.fn(), getLearners: vi.fn(), getCohorts: vi.fn(), getLearnersByCohort: vi.fn(), getCurrentMentor: vi.fn(), login: vi.fn(), logout: vi.fn() }))

const dashboard = {
  dateReference: '2026-08-15',
  summary: { red: 1, orange: 1, total: 3 },
  learners: [
    { id: 'APP1', name: 'Moussa Ndiaye', cohort: 'Dev Web', absences: 3, daysSinceLastConnection: 4, progress: 43, riskLevel: 'rouge' },
    { id: 'APP2', name: 'Awa Fall', cohort: 'Dev Web', absences: 1, daysSinceLastConnection: 2, progress: 65, riskLevel: 'orange' },
  ],
}

// Voir LearnerDetailPage.test.jsx : l'en-tete a besoin du fournisseur de session.
function LocationDisplay() {
  const location = useLocation()
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>
}

function renderPage(entry = '/learner-success') {
  return render(<ToastProvider><AuthProvider><MemoryRouter initialEntries={[entry]}><LearnerSuccessPage /><LocationDisplay /></MemoryRouter></AuthProvider></ToastProvider>)
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

describe('LearnerSuccessPage', () => {
  it('affiche le niveau de risque et les apprenants dans l’ordre fourni par le service', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue([])
    getAlerts.mockResolvedValue({ total: 8, open: 5, critical: 2 })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    expect(screen.getAllByText('Risque élevé')).not.toHaveLength(0)
    expect(screen.getAllByText('Risque modéré')).not.toHaveLength(0)
    const cards = document.querySelectorAll('.learner-card')
    expect(cards[0]).toHaveTextContent('Moussa Ndiaye')
    expect(cards[1]).toHaveTextContent('Awa Fall')
    expect(screen.getByRole('link', { name: /ouvrir la fiche de moussa ndiaye/i })).toHaveAttribute('href', '/learner-success/learners/APP1')
    expect(screen.getByRole('heading', { name: 'Alertes ouvertes' })).toBeInTheDocument()
    expect(screen.getByText('Dont critiques')).toBeInTheDocument()
    expect(screen.getByText('2', { selector: '.alerts-summary strong' })).toBeInTheDocument()
    expect(getAlerts).toHaveBeenCalledTimes(1)
    expect(getAlerts.mock.calls[0]).toEqual([])
  })

  it('affiche un état neutre lorsqu’il n’y a aucune alerte ouverte', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue([])
    getAlerts.mockResolvedValue({ total: 0, open: 0, critical: 0 })
    renderPage()
    expect(await screen.findByText('Aucune alerte ouverte actuellement.')).toBeInTheDocument()
  })

  it('met en avant un aperçu limité et priorisé avant la liste complète', async () => {
    getLearners.mockResolvedValue({
      ...dashboard,
      learners: [
        { ...dashboard.learners[1], id: 'ORANGE', name: 'Orange', daysSinceLastConnection: 20 },
        { ...dashboard.learners[0], id: 'RED-1', name: 'Rouge 1', daysSinceLastConnection: 1 },
        { ...dashboard.learners[0], id: 'RED-9', name: 'Rouge 9', daysSinceLastConnection: 9 },
        { ...dashboard.learners[0], id: 'RED-3', name: 'Rouge 3', daysSinceLastConnection: 3 },
        { ...dashboard.learners[1], id: 'ORANGE-2', name: 'Orange 2', daysSinceLastConnection: 10 },
      ],
    })
    getCohorts.mockResolvedValue([])
    getAlerts.mockResolvedValue({ total: 2, open: 2, critical: 1 })
    renderPage()

    await screen.findAllByText('Rouge 9')
    expect(screen.getByRole('heading', { name: 'À traiter maintenant' })).toBeInTheDocument()
    expect([...document.querySelectorAll('.priority-learner h3')].map(({ textContent }) => textContent))
      .toEqual(['Rouge 9', 'Rouge 3', 'Rouge 1', 'Orange'])
    expect(screen.getByRole('link', { name: 'Ouvrir la fiche prioritaire de Rouge 9' })).toHaveAttribute('href', '/learner-success/learners/RED-9')
    expect(screen.getByRole('heading', { name: 'Tous les apprenants nécessitant votre attention' })).toBeInTheDocument()
  })

  it('conserve les appels existants uniquement pour le centre de priorisation', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue([])
    getAlerts.mockResolvedValue({ total: 1, open: 1, critical: 0 })
    renderPage()

    await screen.findAllByText('Moussa Ndiaye')
    expect(getLearners).toHaveBeenCalledTimes(1)
    expect(getCohorts).toHaveBeenCalledTimes(1)
    expect(getAlerts).toHaveBeenCalledTimes(1)
    expect(getLearnersByCohort).not.toHaveBeenCalled()
  })

  it('laisse le dashboard utilisable si les alertes échouent', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue([])
    getAlerts.mockRejectedValue(new Error('offline'))
    renderPage()
    expect((await screen.findAllByText('Moussa Ndiaye'))[0]).toBeInTheDocument()
    expect(screen.getByText('Les alertes ne sont pas disponibles pour le moment.')).toBeInTheDocument()
  })

  it('affiche un état vide explicite', async () => {
    getLearners.mockResolvedValue({ ...dashboard, learners: [] })
    getCohorts.mockResolvedValue([])
    renderPage()
    expect(await screen.findByText('Aucun apprenant à prioriser')).toBeInTheDocument()
    expect(screen.getByText('Aucun apprenant ne nécessite une attention particulière pour le moment.')).toBeInTheDocument()
  })

  it('affiche une erreur et permet de réessayer', async () => {
    getLearners.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(dashboard)
    getCohorts.mockResolvedValue([])
    renderPage()
    expect(await screen.findByText('Impossible de charger le suivi')).toBeInTheDocument()
    screen.getByRole('button', { name: 'Réessayer' }).click()
    await waitFor(() => expect(screen.getAllByText('Moussa Ndiaye')[0]).toBeInTheDocument())
    expect(getLearners).toHaveBeenCalledTimes(2)
  })

  it('ne rend aucun vert et affiche les cartes dans l’ordre de priorité', async () => {
    getLearners.mockResolvedValue({
      ...dashboard,
      learners: [
        { ...dashboard.learners[1], id: 'ORANGE', name: 'Orange', daysSinceLastConnection: 12 },
        { ...dashboard.learners[0], id: 'VERT', name: 'Vert', riskLevel: 'vert', daysSinceLastConnection: 30 },
        { ...dashboard.learners[0], id: 'ROUGE-2', name: 'Rouge 2', daysSinceLastConnection: 2 },
        { ...dashboard.learners[0], id: 'ROUGE-14', name: 'Rouge 14', daysSinceLastConnection: 14 },
      ],
    })
    getCohorts.mockResolvedValue([])
    renderPage()

    expect((await screen.findAllByText('Rouge 14'))[0]).toBeInTheDocument()
    expect(screen.queryByText('Vert')).not.toBeInTheDocument()
    expect([...document.querySelectorAll('.learner-card h3')].map(({ textContent }) => textContent)).toEqual(['Rouge 14', 'Rouge 2', 'Orange'])
    expect(screen.getByLabelText('Risque')).toHaveValue('all')
    expect(screen.getByLabelText('Trier par')).toHaveValue('priority')
  })

  it('filtre puis trie la liste visible sans déclencher une nouvelle requête', async () => {
    getLearners.mockResolvedValue({
      ...dashboard,
      learners: [
        { ...dashboard.learners[0], id: 'RED', name: 'Rouge', riskLevel: 'rouge', absences: 1, progress: 70, daysSinceLastConnection: 3 },
        { ...dashboard.learners[1], id: 'ORANGE-A', name: 'Orange A', riskLevel: 'orange', absences: 7, progress: 80, daysSinceLastConnection: 10 },
        { ...dashboard.learners[1], id: 'ORANGE-B', name: 'Orange B', riskLevel: 'orange', absences: 3, progress: 20, daysSinceLastConnection: 5 },
        { ...dashboard.learners[0], id: 'GREEN', name: 'Vert', riskLevel: 'vert' },
      ],
    })
    getCohorts.mockResolvedValue([])
    renderPage()
    await screen.findAllByText('Rouge')
    fireEvent.change(screen.getByLabelText('Risque'), { target: { value: 'orange' } })
    expect([...document.querySelectorAll('.learner-card h3')].map(({ textContent }) => textContent)).not.toContain('Rouge')
    expect(screen.getAllByText('Orange A')[0]).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Trier par'), { target: { value: 'progress' } })
    expect([...document.querySelectorAll('.learner-card h3')].map(({ textContent }) => textContent)).toEqual(['Orange B', 'Orange A'])
    expect(getLearners).toHaveBeenCalledTimes(1)
    expect(getLearnersByCohort).not.toHaveBeenCalled()
  })

  it('lit les filtres valides dans l’URL et charge directement la cohorte autorisée', async () => {
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockResolvedValue(dashboard)
    renderPage('/learner-success?cohorte=Dev%20Web%20-%20Dakar%202025&risque=rouge&tri=absences')

    await screen.findAllByText('Moussa Ndiaye')
    expect(screen.getByLabelText('Cohorte')).toHaveValue('Dev Web - Dakar 2025')
    expect(screen.getByLabelText('Risque')).toHaveValue('rouge')
    expect(screen.getByLabelText('Trier par')).toHaveValue('absences')
    expect(getLearnersByCohort).toHaveBeenCalledWith('Dev Web - Dakar 2025')
    expect(getLearners).not.toHaveBeenCalled()
  })

  it('synchronise les changements de filtres avec l’URL sans recharger pour risque ou tri', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockResolvedValue(dashboard)
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')

    fireEvent.change(screen.getByLabelText('Risque'), { target: { value: 'orange' } })
    expect(screen.getByTestId('location')).toHaveTextContent('?risque=orange')
    fireEvent.change(screen.getByLabelText('Trier par'), { target: { value: 'progress' } })
    expect(screen.getByTestId('location')).toHaveTextContent('?risque=orange&tri=progression')
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('?risque=orange&tri=progression&cohorte=Dev+Web+-+Dakar+2025'))
    expect(getLearnersByCohort).toHaveBeenCalledWith('Dev Web - Dakar 2025')
  })

  it('retire les paramètres invalides et revient aux valeurs sûres', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    renderPage('/learner-success?cohorte=Inconnue&risque=vert&tri=autre')

    await screen.findAllByText('Moussa Ndiaye')
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/learner-success'))
    expect(screen.getByLabelText('Cohorte')).toHaveValue('')
    expect(screen.getByLabelText('Risque')).toHaveValue('all')
    expect(screen.getByLabelText('Trier par')).toHaveValue('priority')
  })

  it('restaure le scroll transmis par la fiche après le rendu de la liste', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue([])
    const scrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    renderPage({ pathname: '/learner-success', state: { scrollY: 480 } })

    await screen.findAllByText('Moussa Ndiaye')
    await waitFor(() => expect(scrollTo).toHaveBeenCalledWith({ top: 480, behavior: 'auto' }))
  })

  it('affiche un état vide lorsque le risque sélectionné ne correspond à aucun apprenant', async () => {
    getLearners.mockResolvedValue({ ...dashboard, learners: [{ ...dashboard.learners[1], riskLevel: 'orange' }] })
    getCohorts.mockResolvedValue([])
    renderPage()
    await screen.findAllByText('Orange')
    fireEvent.change(screen.getByLabelText('Risque'), { target: { value: 'rouge' } })
    expect(await screen.findByText('Aucun apprenant ne correspond aux filtres sélectionnés.')).toBeInTheDocument()
  })

  it('recharge la liste et les compteurs pour la cohorte sélectionnée', async () => {
    const cohortDashboard = { ...dashboard, summary: { red: 2, orange: 0, total: 2 }, learners: [{ ...dashboard.learners[0], id: 'APP3', name: 'Fatou Diop' }] }
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockResolvedValue(cohortDashboard)
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    expect((await screen.findAllByText('Fatou Diop'))[0]).toBeInTheDocument()
    expect(screen.queryByText('Moussa Ndiaye')).not.toBeInTheDocument()
    expect(screen.getAllByText('2', { selector: '.summary-card strong' })).toHaveLength(2)
    expect(document.querySelector('.summary-card--red')).toHaveTextContent('Risque élevé2')
    expect(document.querySelector('.summary-card--orange')).toHaveTextContent('Risque modéré0')
    expect(document.querySelector('.summary-card--neutral')).toHaveTextContent('Total suivi2')
    expect(getLearnersByCohort).toHaveBeenCalledWith('Dev Web - Dakar 2025')
  })

  it('revient à la liste générale en sélectionnant toutes les cohortes', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockResolvedValue({ ...dashboard, learners: [] })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    await screen.findByText('Aucun apprenant à prioriser')
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: '' } })
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })
    expect(getLearners).toHaveBeenCalledTimes(2)
  })

  it('combine la cohorte, le risque et le tri sur les données de la cohorte', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockResolvedValue({
      ...dashboard,
      learners: [
        { ...dashboard.learners[0], id: 'RED-LOW', name: 'Rouge peu absent', riskLevel: 'rouge', absences: 1 },
        { ...dashboard.learners[0], id: 'RED-HIGH', name: 'Rouge très absent', riskLevel: 'rouge', absences: 8 },
        { ...dashboard.learners[1], id: 'ORANGE', name: 'Orange', riskLevel: 'orange', absences: 12 },
      ],
    })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    await screen.findAllByText('Rouge peu absent')
    fireEvent.change(screen.getByLabelText('Risque'), { target: { value: 'rouge' } })
    fireEvent.change(screen.getByLabelText('Trier par'), { target: { value: 'absences' } })
    expect([...document.querySelectorAll('.learner-card h3')].map(({ textContent }) => textContent)).toEqual(['Rouge très absent', 'Rouge peu absent'])
    expect(getLearnersByCohort).toHaveBeenCalledTimes(1)
  })

  it('conserve la liste générale si le chargement des cohortes échoue', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockRejectedValue(new Error('offline'))
    renderPage()
    expect((await screen.findAllByText('Moussa Ndiaye'))[0]).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Impossible de charger les cohortes')
  })

  it('gère une erreur de chargement pour une cohorte et permet de revenir à toutes les cohortes', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockRejectedValue({ status: 404 })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    expect(await screen.findByText('Cette cohorte n’est plus disponible ou son suivi ne peut pas être chargé. Vous pouvez revenir à toutes les cohortes.')).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: '' } })
    expect((await screen.findAllByText('Moussa Ndiaye'))[0]).toBeInTheDocument()
  })
  // --- Restriction par mentor : mono-cohorte, multi-cohortes, acces refuse ---

  it('mentor mono-cohorte : le sélecteur ne propose que la cohorte qui lui est attribuée', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })
    expect([...screen.getByLabelText('Cohorte').options].map(({ textContent }) => textContent))
      .toEqual(['Toutes les cohortes', 'Dev Web - Dakar 2025'])
    expect(screen.queryByRole('option', { name: 'Data Analyse - Dakar 2025' })).not.toBeInTheDocument()
  })

  it('mentor multi-cohortes : chaque cohorte attribuée est sélectionnable et recharge la liste', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025', 'Dev Web - En ligne 2025'])
    getLearnersByCohort
      .mockResolvedValueOnce({ ...dashboard, summary: { red: 1, orange: 0, total: 1 }, learners: [dashboard.learners[0]] })
      .mockResolvedValueOnce({ ...dashboard, summary: { red: 0, orange: 1, total: 1 }, learners: [dashboard.learners[1]] })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - En ligne 2025' })
    expect([...screen.getByLabelText('Cohorte').options]).toHaveLength(3)

    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    await waitFor(() => expect(screen.queryByText('Awa Fall')).not.toBeInTheDocument())
    expect(screen.getAllByText('Moussa Ndiaye')[0]).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - En ligne 2025' } })
    await screen.findAllByText('Awa Fall')
    expect(screen.queryByText('Moussa Ndiaye')).not.toBeInTheDocument()
    expect(getLearnersByCohort.mock.calls.map(([cohorte]) => cohorte))
      .toEqual(['Dev Web - Dakar 2025', 'Dev Web - En ligne 2025'])
  })

  it('accès non autorisé : un 403 affiche un refus explicite et ramène à toutes les cohortes', async () => {
    getLearners.mockResolvedValue(dashboard)
    getCohorts.mockResolvedValue(['Dev Web - Dakar 2025'])
    getLearnersByCohort.mockRejectedValue({ status: 403, detail: "La cohorte 'Data Analyse - Dakar 2025' n'est pas attribuée au mentor papa.malick" })
    renderPage()
    await screen.findAllByText('Moussa Ndiaye')
    await screen.findByRole('option', { name: 'Dev Web - Dakar 2025' })

    fireEvent.change(screen.getByLabelText('Cohorte'), { target: { value: 'Dev Web - Dakar 2025' } })
    expect(await screen.findByText('Cohorte non autorisée')).toBeInTheDocument()
    expect(screen.queryByText('Moussa Ndiaye')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Revenir à toutes les cohortes' }))
    expect((await screen.findAllByText('Moussa Ndiaye'))[0]).toBeInTheDocument()
    expect(screen.getByLabelText('Cohorte')).toHaveValue('')
  })
})
