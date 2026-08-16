const RISK_PRIORITY = { rouge: 0, orange: 1 }

function riskLevel(learner) {
  return learner.score ?? learner.riskLevel
}

function daysSinceLastConnection(learner) {
  return learner.jours_depuis_connexion ?? learner.daysSinceLastConnection
}

function learnerName(learner) {
  return learner.nom ?? learner.name ?? ''
}

function metric(learner, apiKey, viewKey) {
  return learner[apiKey] ?? learner[viewKey] ?? 0
}

export function filterLearnersByRisk(learners, selectedRisk = 'all') {
  return learners.filter((learner) => {
    const risk = riskLevel(learner)
    if (risk !== 'rouge' && risk !== 'orange') return false
    return selectedRisk === 'all' || risk === selectedRisk
  })
}

export function sortLearners(learners, selectedSort = 'priority') {
  return [...learners].sort((first, second) => {
    if (selectedSort === 'priority') {
      const riskDifference = RISK_PRIORITY[riskLevel(first)] - RISK_PRIORITY[riskLevel(second)]
      if (riskDifference !== 0) return riskDifference
      const inactivityDifference = daysSinceLastConnection(second) - daysSinceLastConnection(first)
      if (inactivityDifference !== 0) return inactivityDifference
    }

    if (selectedSort === 'inactivity') {
      const inactivityDifference = daysSinceLastConnection(second) - daysSinceLastConnection(first)
      if (inactivityDifference !== 0) return inactivityDifference
    }

    if (selectedSort === 'absences') {
      const absencesDifference = metric(second, 'nb_absences', 'absences') - metric(first, 'nb_absences', 'absences')
      if (absencesDifference !== 0) return absencesDifference
    }

    if (selectedSort === 'progress') {
      const progressDifference = metric(first, 'progression_modules', 'progress') - metric(second, 'progression_modules', 'progress')
      if (progressDifference !== 0) return progressDifference
    }

    return learnerName(first).localeCompare(learnerName(second), 'fr')
  })
}

export function getPriorityLearners(learners) {
  return sortLearners(filterLearnersByRisk(learners), 'priority')
}
