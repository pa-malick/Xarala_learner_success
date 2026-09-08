import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ReengagementSection from './ReengagementSection'
import { getReengagement } from '../../services/learnerSuccessApi'

vi.mock('../../services/learnerSuccessApi', () => ({ getReengagement: vi.fn() }))

const detected = {
  etat: 'reprise_detectee',
  libelle: 'Reprise detectee',
  date_intervention: '2026-08-06',
  jours_observes_avant: 9,
  jours_observes_apres: 9,
  resume_avant: { taux_presence: 77.8, moyenne_connexions_par_jour: 0, progression_gagnee: 0 },
  resume_apres: { taux_presence: 100, moyenne_connexions_par_jour: 0.22, progression_gagnee: 4.9 },
  signaux: [
    { code: 'presence', libelle: 'Taux de présence', avant: 77.8, apres: 100, en_hausse: true },
    { code: 'connexions', libelle: 'Connexions par jour', avant: 0.11, apres: 0.22, en_hausse: false },
    { code: 'progression', libelle: 'Progression gagnée', avant: 0, apres: 4.9, en_hausse: true },
  ],
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

describe('ReengagementSection', () => {
  it('affiche une reprise avec les résumés avant/après et les indications pilotées par le backend', async () => {
    getReengagement.mockResolvedValue(detected)
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Reprise détectée')).toBeInTheDocument()
    expect(getReengagement).toHaveBeenCalledWith('APP1')
    expect(getReengagement).toHaveBeenCalledTimes(1)
    expect(screen.getByText('77,8 %')).toBeInTheDocument()
    expect(screen.getByText('100 %')).toBeInTheDocument()
    expect(screen.getByText('0 / jour')).toBeInTheDocument()
    expect(screen.getByText('0,22 / jour')).toBeInTheDocument()
    expect(screen.getByText('0 pts')).toBeInTheDocument()
    expect(screen.getByText('4,9 pts')).toBeInTheDocument()
    expect(screen.getAllByText('↑ En hausse')).toHaveLength(2)
    expect(screen.getByText(/6 août 2026/)).toBeInTheDocument()
  })

  it('présente les données avant/après sans reprise détectée', async () => {
    getReengagement.mockResolvedValue({
      etat: 'pas_encore_de_reprise', signaux: [],
      resume_avant: { taux_presence: 50, moyenne_connexions_par_jour: 2, progression_gagnee: 5 },
      resume_apres: { taux_presence: 50, moyenne_connexions_par_jour: 2, progression_gagnee: 5 },
    })
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Aucun signe de reprise n’est encore observé.')).toBeInTheDocument()
    expect(screen.getAllByText('50 %')).toHaveLength(2)
    expect(screen.queryByText('↑ En hausse')).not.toBeInTheDocument()
  })

  it('affiche les seules données partielles disponibles sans remplacer une absence par zéro', async () => {
    getReengagement.mockResolvedValue({
      etat: 'donnees_insuffisantes', date_intervention: '2026-08-06', jours_observes_avant: 1, jours_observes_apres: 1, signaux: [],
      resume_avant: { taux_presence: 0 }, resume_apres: { taux_presence: null },
    })
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Il est encore trop tôt pour conclure sur le réengagement de cet apprenant.')).toBeInTheDocument()
    expect(screen.getByText('0 %')).toBeInTheDocument()
    expect(screen.getByText('Non disponible')).toBeInTheDocument()
    expect(screen.queryByText('Connexions')).not.toBeInTheDocument()
  })

  it('reste compact quand aucune intervention n’existe', async () => {
    getReengagement.mockResolvedValue({ etat: 'aucune_intervention', signaux: [], resume_avant: null, resume_apres: null })
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Aucune intervention n’a encore été enregistrée pour cet apprenant.')).toBeInTheDocument()
    expect(screen.queryByLabelText('Comparaison de l’activité avant et après l’intervention')).not.toBeInTheDocument()
  })

  it('conserve la section et permet de réessayer après une erreur API', async () => {
    getReengagement.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(detected)
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Impossible de charger le suivi post-intervention.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    await waitFor(() => expect(screen.getByText('Reprise détectée')).toBeInTheDocument())
    expect(getReengagement).toHaveBeenCalledTimes(2)
  })

  it('rafraîchit les données lorsque la clé de rafraîchissement change', async () => {
    getReengagement.mockResolvedValueOnce({ etat: 'aucune_intervention', signaux: [] }).mockResolvedValueOnce({ etat: 'donnees_insuffisantes', signaux: [] })
    const view = render(<ReengagementSection learnerId="APP1" refreshKey={0} />)
    expect(await screen.findByText('Aucune intervention n’a encore été enregistrée pour cet apprenant.')).toBeInTheDocument()
    view.rerender(<ReengagementSection learnerId="APP1" refreshKey={1} />)
    expect(await screen.findByText('Il est encore trop tôt pour conclure sur le réengagement de cet apprenant.')).toBeInTheDocument()
    expect(getReengagement).toHaveBeenCalledTimes(2)
  })
})
