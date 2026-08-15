import { describe, expect, it, vi } from 'vitest'
import { getLearners, toLearnerSuccessDashboard } from './learnerSuccessApi'

const apiPayload = {
  total: 3,
  date_reference: '2026-08-15',
  repartition: { rouge: 1, orange: 1, vert: 1 },
  apprenants: [
    { apprenant_id: 'APP3', nom: 'Vert', cohorte: 'Cohorte A', nb_absences: 0, jours_depuis_connexion: 0, progression_modules: 90, score: 'vert' },
    { apprenant_id: 'APP2', nom: 'Orange', cohorte: 'Cohorte A', nb_absences: 2, jours_depuis_connexion: 7, progression_modules: 50, score: 'orange' },
    { apprenant_id: 'APP1', nom: 'Rouge', cohorte: 'Cohorte A', nb_absences: 4, jours_depuis_connexion: 3, progression_modules: 20, score: 'rouge' },
  ],
}

describe('toLearnerSuccessDashboard', () => {
  it('exclut les verts, transforme les données et priorise les rouges', () => {
    const dashboard = toLearnerSuccessDashboard(apiPayload)
    expect(dashboard.summary).toEqual({ red: 1, orange: 1, total: 3 })
    expect(dashboard.learners.map(({ id }) => id)).toEqual(['APP1', 'APP2'])
    expect(dashboard.learners[0]).toMatchObject({ name: 'Rouge', riskLevel: 'rouge', daysSinceLastConnection: 3 })
  })
})

describe('getLearners', () => {
  it('appelle le endpoint apprenants et retourne le dashboard transformé', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => apiPayload })
    await expect(getLearners()).resolves.toEqual(expect.objectContaining({ learners: expect.arrayContaining([expect.objectContaining({ id: 'APP1' })]) }))
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants', {})
    fetchMock.mockRestore()
  })
})
