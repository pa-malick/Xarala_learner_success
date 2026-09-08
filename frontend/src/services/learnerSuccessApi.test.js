import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { closeTemporarySituation, createIntervention, getAlerts, getCurrentMentor, login, logout, createTemporarySituation, getCohorts, getInterventions, getLearnerById, getLearners, getLearnersByCohort, getRecentActivity, getReengagement, getTemporarySituation, toAlertsSummary, toLearnerSuccessDashboard } from './learnerSuccessApi'
import { clearSession, readMentor, readToken, saveSession } from './session'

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

// Le mentor n'est plus dans l'URL : il voyage dans l'en-tete Authorization.
// Chaque test part donc d'une session ouverte, comme apres une connexion.
const JETON = 'jeton-de-test'
const ENTETES = { headers: { Authorization: `Bearer ${JETON}` } }

beforeEach(() => { saveSession({ token: JETON, mentor: { mentor_id: 'papa.malick', nom: 'Papa Malick', cohortes: [] } }) })
afterEach(() => { clearSession() })

describe('toLearnerSuccessDashboard', () => {
  it('exclut les verts, transforme les données et priorise les rouges', () => {
    const dashboard = toLearnerSuccessDashboard(apiPayload)
    expect(dashboard.summary).toEqual({ red: 1, orange: 1, total: 3 })
    expect(dashboard.learners.map(({ id }) => id)).toEqual(['APP3', 'APP2', 'APP1'])
    expect(dashboard.learners[2]).toMatchObject({ name: 'Rouge', riskLevel: 'rouge', daysSinceLastConnection: 3 })
  })

  it('préserve les données et leur ordre pour que la vue applique les filtres et le tri', () => {
    const dashboard = toLearnerSuccessDashboard({ ...apiPayload, apprenants: [
      { ...apiPayload.apprenants[1], apprenant_id: 'ORANGE-2', jours_depuis_connexion: 2 },
      { ...apiPayload.apprenants[2], apprenant_id: 'RED-2', jours_depuis_connexion: 12 },
      apiPayload.apprenants[1],
      apiPayload.apprenants[2],
    ] })
    expect(dashboard.learners.map(({ id }) => id)).toEqual(['ORANGE-2', 'RED-2', 'APP2', 'APP1'])
  })
})

describe('getLearners', () => {
  it('appelle le endpoint apprenants et retourne le dashboard transformé', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => apiPayload })
    await expect(getLearners()).resolves.toEqual(expect.objectContaining({ learners: expect.arrayContaining([expect.objectContaining({ id: 'APP1' })]) }))
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants', ENTETES)
    fetchMock.mockRestore()
  })
})

describe('getAlerts', () => {
  it('appelle uniquement GET /alertes et conserve les agrégats fournis par le backend', async () => {
    const payload = { total: 8, ouvertes: 5, rouges: 2, alertes: [{ alerte_id: 'ALT1', nom: 'Awa', score: 'rouge' }] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getAlerts()).resolves.toEqual({ total: 8, open: 5, critical: 2 })
    expect(fetchMock).toHaveBeenCalledWith('/api/alertes', ENTETES)
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(fetchMock.mock.calls[0][0]).not.toContain('/alertes/scan')
    fetchMock.mockRestore()
  })

  it('garde les compteurs backend à zéro si la liste détaillée est absente', () => {
    expect(toAlertsSummary({ total: 0, ouvertes: 0, rouges: 0 })).toEqual({ total: 0, open: 0, critical: 0 })
  })
})

describe('cohortes', () => {
  it('charge les cohortes depuis le endpoint dédié', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({ total: 1, cohortes: ['Dev Web - Dakar 2025'] }) })
    await expect(getCohorts()).resolves.toEqual(['Dev Web - Dakar 2025'])
    expect(fetchMock).toHaveBeenCalledWith('/api/cohortes', ENTETES)
    fetchMock.mockRestore()
  })

  it('charge les apprenants d’une cohorte avec un nom encodé', async () => {
    const cohortPayload = { ...apiPayload, apprenants: [apiPayload.apprenants[1], apiPayload.apprenants[0], apiPayload.apprenants[2]] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => cohortPayload })
    await expect(getLearnersByCohort('Dev Web - Dakar 2025')).resolves.toMatchObject({ learners: [expect.objectContaining({ id: 'APP2' }), expect.objectContaining({ id: 'APP3' }), expect.objectContaining({ id: 'APP1' })] })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/cohortes/Dev%20Web%20-%20Dakar%202025/apprenants',
      ENTETES,
    )
    fetchMock.mockRestore()
  })
})

describe('getLearnerById', () => {
  it('appelle le détail de l’apprenant et conserve les libellés des raisons backend', async () => {
    const detail = { ...apiPayload.apprenants[2], raisons: [{ code: 'inactivite_prolongee', libelle: '7 jours sans connexion (seuil critique : 7)', niveau: 'rouge' }] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => detail })
    await expect(getLearnerById('APP1')).resolves.toMatchObject({ id: 'APP1', reasons: detail.raisons })
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP1', ENTETES)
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
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/activite-recente?jours=30', ENTETES)
    fetchMock.mockRestore()
  })
})

describe('interventions', () => {
  it('crée une intervention avec cause et note, l’auteur venant du jeton', async () => {
    const payload = { intervention_id: 'INT1', type_action: 'appel' }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(createIntervention('APP 1', { type_action: 'appel', cause: 'technique', note: 'Injoignable' })).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/interventions', {
      method: 'POST', headers: { ...ENTETES.headers, 'Content-Type': 'application/json' }, body: JSON.stringify({ type_action: 'appel', cause: 'technique', note: 'Injoignable' }),
    })
    fetchMock.mockRestore()
  })

  it.each([
    ['une cause seule', { type_action: 'entretien', cause: 'financiere' }, { type_action: 'entretien', cause: 'financiere' }],
    ['une note seule', { type_action: 'appel', note: 'Rappeler lundi' }, { type_action: 'appel', note: 'Rappeler lundi' }],
    ['ni cause ni note', { type_action: 'appel' }, { type_action: 'appel' }],
  ])('accepte %s sans ajouter de champ vide', async (_label, input, expectedBody) => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({ intervention_id: 'INT1' }) })
    await createIntervention('APP1', input)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP1/interventions', expect.objectContaining({ body: JSON.stringify(expectedBody) }))
    fetchMock.mockRestore()
  })

  it('charge les interventions sans modifier leur ordre backend', async () => {
    const interventions = [{ intervention_id: 'NEW' }, { intervention_id: 'OLD' }]
    const payload = { apprenant_id: 'APP1', nom: 'Rouge', total: 2, interventions }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getInterventions('APP1')).resolves.toEqual(interventions)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP1/interventions', ENTETES)
    fetchMock.mockRestore()
  })
})

describe('getReengagement', () => {
  it('appelle le suivi post-intervention du bon apprenant', async () => {
    const payload = { etat: 'aucune_intervention', signaux: [] }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })
    await expect(getReengagement('APP 1')).resolves.toEqual(payload)
    expect(fetchMock).toHaveBeenCalledWith('/api/apprenants/APP%201/reengagement', ENTETES)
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
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/apprenants/APP%201/situation-temporaire', ENTETES)
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/apprenants/APP%201/situation-temporaire', { method: 'POST', headers: { ...ENTETES.headers, 'Content-Type': 'application/json' }, body: JSON.stringify({ motif: 'Panne de machine', note: 'PC en réparation' }) })
    expect(fetchMock).toHaveBeenNthCalledWith(3, '/api/apprenants/APP%201/situation-temporaire', { method: 'DELETE', ...ENTETES })
    fetchMock.mockRestore()
  })

  it('conserve le detail français fourni dans une erreur API', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 409, json: async () => ({ detail: 'Une situation est déjà ouverte.' }) })
    await expect(createTemporarySituation('APP1', { motif: 'Panne' })).rejects.toMatchObject({ status: 409, detail: 'Une situation est déjà ouverte.' })
    fetchMock.mockRestore()
  })
})

describe('session mentor', () => {
  it('la connexion enregistre le jeton et le profil rendus par le serveur', async () => {
    clearSession()
    const payload = { access_token: 'nouveau-jeton', token_type: 'bearer', expires_in: 43200, mentor: { mentor_id: 'awa.ndiaye', nom: 'Awa Ndiaye', cohortes: ['Data Analyse'] } }
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => payload })

    await expect(login('awa.ndiaye', 'xarala2026')).resolves.toEqual(payload.mentor)
    expect(fetchMock).toHaveBeenCalledWith('/api/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mentor_id: 'awa.ndiaye', mot_de_passe: 'xarala2026' }),
    })
    expect(readToken()).toBe('nouveau-jeton')
    expect(readMentor()).toEqual(payload.mentor)
    fetchMock.mockRestore()
  })

  it('le mot de passe ne part que dans le corps, jamais dans l’URL', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({ access_token: 't', mentor: {} }) })
    await login('awa.ndiaye', 'xarala2026')
    expect(fetchMock.mock.calls[0][0]).not.toContain('xarala2026')
    fetchMock.mockRestore()
  })

  it('une connexion refusée laisse la session vide', async () => {
    clearSession()
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'Identifiant ou mot de passe incorrect' }) })
    await expect(login('awa.ndiaye', 'faux')).rejects.toMatchObject({ status: 401 })
    expect(readToken()).toBeNull()
    fetchMock.mockRestore()
  })

  it('un 401 sur une route de données efface la session périmée', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'Jeton expire' }) })
    await expect(getLearners()).rejects.toMatchObject({ status: 401 })
    expect(readToken()).toBeNull()
    fetchMock.mockRestore()
  })

  it('un 403 ne déconnecte pas : le jeton reste valide, c’est l’accès qui est refusé', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: false, status: 403, json: async () => ({ detail: 'Cohorte non attribuée' }) })
    await expect(getLearnersByCohort('Data Analyse')).rejects.toMatchObject({ status: 403 })
    expect(readToken()).toBe(JETON)
    fetchMock.mockRestore()
  })

  it('la déconnexion vide le jeton et le profil', () => {
    expect(readToken()).toBe(JETON)
    logout()
    expect(readToken()).toBeNull()
    expect(readMentor()).toBeNull()
  })

  it('sans session, aucun en-tête d’authentification n’est envoyé', async () => {
    clearSession()
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue({ ok: true, json: async () => ({ mentor_id: 'x', nom: 'X', cohortes: [] }) })
    await getCurrentMentor()
    expect(fetchMock).toHaveBeenCalledWith('/api/auth/moi', { headers: {} })
    fetchMock.mockRestore()
  })
})
