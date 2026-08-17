import { CURRENT_MENTOR_ID } from '../config/currentMentor'

const API_BASE_PATH = '/api'

// Le mentor connecte accompagne le parametre : le serveur restreint alors la
// reponse aux cohortes qui lui sont attribuees.
const MENTOR_QUERY = `mentor_id=${encodeURIComponent(CURRENT_MENTOR_ID)}`

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_PATH}${path}`, options)
  if (!response.ok) {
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

export function toLearner(learner) {
  return { id: learner.apprenant_id, name: learner.nom, cohort: learner.cohorte, absences: learner.nb_absences, daysSinceLastConnection: learner.jours_depuis_connexion, progress: learner.progression_modules, riskLevel: learner.score }
}

export function toLearnerSuccessDashboard(payload) {
  const learners = (payload.apprenants ?? []).map(toLearner)
  return { dateReference: payload.date_reference, summary: { red: payload.repartition?.rouge ?? 0, orange: payload.repartition?.orange ?? 0, total: payload.total ?? learners.length }, learners }
}

export async function getLearners() {
  return toLearnerSuccessDashboard(await request(`/apprenants?${MENTOR_QUERY}`))
}

export async function getCohorts() {
  const payload = await request(`/cohortes?${MENTOR_QUERY}`)
  return payload.cohortes ?? []
}

export async function getLearnersByCohort(cohort) {
  return toLearnerSuccessDashboard(
    await request(`/cohortes/${encodeURIComponent(cohort)}/apprenants?${MENTOR_QUERY}`),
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

export async function createIntervention(id, mentorId, payload) {
  return request(`/apprenants/${encodeURIComponent(id)}/interventions?mentor_id=${encodeURIComponent(mentorId)}`, {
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
