import { describe, expect, it, vi } from 'vitest'
import { closeTemporarySituation, createIntervention, createTemporarySituation, getInterventions, getLearnerById, getLearners, getRecentActivity, getReengagement, getTemporarySituation, toLearnerSuccessDashboard } from './learnerSuccessApi'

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

describe('getLearnerById', () => {
  it('appelle le détail de l’apprenant et conserve les libellés des raisons backend', async () => {
    const detail = { ...apiPayload.apprenants[2], raisons: [{ code: 'inactivite_prolongee', libelle: '7 jours sans connexion (seuil critique : 7)', niveau: 'rouge' }] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => detail })
    await expect(getLearnerById('APP1')).resolves.toMatchObject({ id: 'APP1', reasons: detail.raisons })
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP1', {})
    fetchMock.mockRestore()
  })

  it('expose le statut HTTP pour traiter un apprenant inconnu', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 404 })
    await expect(getLearnerById('UNKNOWN')).rejects.toMatchObject({ status: 404 })
    fetchMock.mockRestore()
  })
})

describe('getRecentActivity', () => {
  it('appelle l’activité récente de l’apprenant pour la période par défaut', async () => {
    const payload = { historique_disponible: false, resume: null, journal: [] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getRecentActivity('APP 1')).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/activite-recente?jours=30', {})
    fetchMock.mockRestore()
  })
})

describe('interventions', () => {
  it('crée une intervention avec le mentor en query, sans date ni auteur dans le body', async () => {
    const payload = { intervention_id: 'INT1', type_action: 'appel' }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(createIntervention('APP 1', 'papa.malick', { type_action: 'appel', note: 'Injoignable' })).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/interventions?mentor_id=papa.malick', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type_action: 'appel', note: 'Injoignable' }),
    })
    fetchMock.mockRestore()
  })

  it('charge les interventions sans modifier leur ordre backend', async () => {
    const payload = [{ intervention_id: 'NEW' }, { intervention_id: 'OLD' }]
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getInterventions('APP1')).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP1/interventions', {})
    fetchMock.mockRestore()
  })
})

describe('getReengagement', () => {
  it('appelle le suivi post-intervention du bon apprenant', async () => {
    const payload = { etat: 'aucune_intervention', signaux: [] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getReengagement('APP 1')).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/reengagement', {})
    fetchMock.mockRestore()
  })
})

describe('situations temporaires', () => {
  it('centralise les appels de lecture, création et clôture', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ situation_en_cours: null, historique: [] }) })
      .mockResolvedValueOnce({ ok: true, status: 201, json: async () => ({ situation_id: 'SIT1' }) })
      .mockResolvedValueOnce({ ok: true, status: 204 })
    await expect(getTemporarySituation('APP 1')).resolves.toEqual({ situation_en_cours: null, historique: [] })
    await expect(createTemporarySituation('APP 1', { motif: 'Panne de machine', note: 'PC en réparation' })).resolves.toEqual({ situation_id: 'SIT1' })
    await expect(closeTemporarySituation('APP 1')).resolves.toBeNull()
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/apprenants/APP%201/situation-temporaire', {})
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/apprenants/APP%201/situation-temporaire', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ motif: 'Panne de machine', note: 'PC en réparation' }) })
    expect(fetchMock).toHaveBeenNthCalledWith(3, '/api/apprenants/APP%201/situation-temporaire', { method: 'DELETE' })
    fetchMock.mockRestore()
  })

  it('conserve le detail français fourni dans une erreur API', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 409, json: async () => ({ detail: 'Une situation est déjà ouverte.' }) })
    await expect(createTemporarySituation('APP1', { motif: 'Panne' })).rejects.toMatchObject({ status: 409, detail: 'Une situation est déjà ouverte.' })
    fetchMock.mockRestore()
  })
})
