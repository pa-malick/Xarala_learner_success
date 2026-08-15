const API_BASE_PATH = '/api'
const RISK_ORDER = { rouge: 0, orange: 1 }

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

export function sortLearnersByRisk(learners) {
  return [...learners].sort((first, second) => {
    const riskDifference = RISK_ORDER[first.riskLevel] - RISK_ORDER[second.riskLevel]
    if (riskDifference !== 0) return riskDifference
    const inactivityDifference = second.daysSinceLastConnection - first.daysSinceLastConnection
    if (inactivityDifference !== 0) return inactivityDifference
    return first.name.localeCompare(second.name, 'fr')
  })
}

export function toLearnerSuccessDashboard(payload) {
  const learners = (payload.apprenants ?? []).filter(({ score }) => score === 'rouge' || score === 'orange').map(toLearner)
  return { dateReference: payload.date_reference, summary: { red: payload.repartition?.rouge ?? 0, orange: payload.repartition?.orange ?? 0, total: payload.total ?? learners.length }, learners: sortLearnersByRisk(learners) }
}

export async function getLearners() {
  return toLearnerSuccessDashboard(await request('/apprenants'))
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
    body: JSON.stringify({ type_action: payload.type_action, ...(payload.note ? { note: payload.note } : {}) }),
  })
}

export async function getInterventions(id) {
  return request(`/apprenants/${encodeURIComponent(id)}/interventions`)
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
