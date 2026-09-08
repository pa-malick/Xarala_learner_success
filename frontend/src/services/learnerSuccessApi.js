import { clearSession, readToken, saveSession } from './session'

// En developpement, le proxy Vite renvoie /api vers l'API locale : rien a
// configurer. En ligne, le front est servi depuis une autre origine que l'API
// et VITE_API_URL porte son adresse complete, injectee au moment du build.
const API_BASE_PATH = (import.meta.env.VITE_API_URL || '/api').replace(/\/$/, '')

// Le jeton porte l'identite du mentor : le serveur en deduit ses cohortes.
// Plus rien a passer dans l'URL, et rien a falsifier depuis le navigateur.
function authHeaders() {
  const token = readToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_PATH}${path}`, {
    ...options,
    headers: { ...authHeaders(), ...options.headers },
  })
  if (!response.ok) {
    // Jeton expire ou revoque : la session locale ne vaut plus rien, on la
    // vide pour que l'application renvoie l'utilisateur vers la connexion.
    if (response.status === 401) clearSession()
    const error = new Error(`Learner Success API error: ${response.status}`)
    error.status = response.status
    try {
      const body = await response.json()
      error.detail = body.detail
    } catch { /* Some error responses have no JSON body. */ }
    throw error
  }
  if (response.status === 204) return null
  return response.json()
}

// --- Session mentor ---------------------------------------------------------

export async function login(mentorId, password) {
  const payload = await request('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ mentor_id: mentorId, mot_de_passe: password }),
  })
  saveSession({ token: payload.access_token, mentor: payload.mentor })
  return payload.mentor
}

export async function getCurrentMentor() {
  return request('/auth/moi')
}

export function logout() {
  clearSession()
}

export function toLearner(learner) {
  return { id: learner.apprenant_id, name: learner.nom, cohort: learner.cohorte, absences: learner.nb_absences, daysSinceLastConnection: learner.jours_depuis_connexion, progress: learner.progression_modules, riskLevel: learner.score }
}

export function toLearnerSuccessDashboard(payload) {
  const learners = (payload.apprenants ?? []).map(toLearner)
  return { dateReference: payload.date_reference, summary: { red: payload.repartition?.rouge ?? 0, orange: payload.repartition?.orange ?? 0, total: payload.total ?? learners.length }, learners }
}

export async function getLearners() {
  return toLearnerSuccessDashboard(await request('/apprenants'))
}

export async function getCohorts() {
  const payload = await request('/cohortes')
  return payload.cohortes ?? []
}

// Une alerte ouverte est un signalement, distinct du risque actuel. Les
// compteurs sont fournis par le backend et ne doivent pas être recalculés ici.
export function toAlertsSummary(payload) {
  return { total: payload.total ?? 0, open: payload.ouvertes ?? 0, critical: payload.rouges ?? 0 }
}

export async function getAlerts() {
  return toAlertsSummary(await request('/alertes'))
}

export async function getLearnersByCohort(cohort) {
  return toLearnerSuccessDashboard(
    await request(`/cohortes/${encodeURIComponent(cohort)}/apprenants`),
  )
}

export function toLearnerDetail(payload) {
  return { ...toLearner(payload), reasons: payload.raisons ?? [] }
}

export async function getLearnerById(id) {
  return toLearnerDetail(await request(`/apprenants/${encodeURIComponent(id)}`))
}

export async function getRecentActivity(id, days = 30) {
  return request(`/apprenants/${encodeURIComponent(id)}/activite-recente?jours=${days}`)
}

// L'auteur n'est plus un argument : le serveur le lit dans le jeton.
export async function createIntervention(id, payload) {
  return request(`/apprenants/${encodeURIComponent(id)}/interventions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type_action: payload.type_action, ...(payload.cause ? { cause: payload.cause } : {}), ...(payload.note ? { note: payload.note } : {}) }),
  })
}

export async function getInterventions(id) {
  const payload = await request(`/apprenants/${encodeURIComponent(id)}/interventions`)
  return payload.interventions ?? []
}

export async function getReengagement(id) {
  return request(`/apprenants/${encodeURIComponent(id)}/reengagement`)
}

export async function getTemporarySituation(id) {
  return request(`/apprenants/${encodeURIComponent(id)}/situation-temporaire`)
}

export async function createTemporarySituation(id, payload) {
  return request(`/apprenants/${encodeURIComponent(id)}/situation-temporaire`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ motif: payload.motif, ...(payload.note ? { note: payload.note } : {}) }),
  })
}

export async function closeTemporarySituation(id) {
  return request(`/apprenants/${encodeURIComponent(id)}/situation-temporaire`, { method: 'DELETE' })
}
