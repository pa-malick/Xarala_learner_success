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
  it('affiche une reprise avec les comparaisons et les indications pilotées par le backend', async () => {
    getReengagement.mockResolvedValue(detected)
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText('Reprise détectée')).toBeInTheDocument()
    expect(getReengagement).toHaveBeenCalledWith('APP1')
    expect(screen.getByText('77,8 %')).toBeInTheDocument()
    expect(screen.getByText('100 %')).toBeInTheDocument()
    expect(screen.getByText('0,11')).toBeInTheDocument()
    expect(screen.getByText('0,22')).toBeInTheDocument()
    expect(screen.getAllByText('↑ En hausse')).toHaveLength(2)
    expect(screen.getByText('↔ Pas de hausse')).toBeInTheDocument()
    expect(screen.getByText(/6 août 2026/)).toBeInTheDocument()
  })

  it.each([
    ['pas_encore_de_reprise', 'Aucun signe de reprise n’est encore observé.'],
    ['donnees_insuffisantes', 'Il est encore trop tôt pour conclure sur le réengagement de cet apprenant.'],
    ['aucune_intervention', 'Aucun suivi post-intervention ne peut encore être calculé.'],
  ])('gère l’état %s même sans signaux', async (etat, message) => {
    getReengagement.mockResolvedValue({ etat, signaux: [] })
    render(<ReengagementSection learnerId="APP1" />)
    expect(await screen.findByText(message)).toBeInTheDocument()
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
    expect(await screen.findByText('Aucun suivi post-intervention ne peut encore être calculé.')).toBeInTheDocument()
    view.rerender(<ReengagementSection learnerId="APP1" refreshKey={1} />)
    expect(await screen.findByText('Il est encore trop tôt pour conclure sur le réengagement de cet apprenant.')).toBeInTheDocument()
    expect(getReengagement).toHaveBeenCalledTimes(2)
  })
})
