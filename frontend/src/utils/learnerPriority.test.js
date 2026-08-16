import { describe, expect, it } from 'vitest'
import { filterLearnersByRisk, sortLearners } from './learnerPriority'

const learner = (id, score, days) => ({ apprenant_id: id, nom: id, score, jours_depuis_connexion: days })

describe('learner filters and sorting', () => {
  it('retire les verts et conserve les rouges et oranges avec Tous les signalés', () => {
    const result = filterLearnersByRisk([
      learner('ORANGE', 'orange', 12),
      learner('VERT', 'vert', 30),
      learner('ROUGE', 'rouge', 2),
    ])

    expect(result.map(({ apprenant_id }) => apprenant_id)).toEqual(['ORANGE', 'ROUGE'])
  })

  it('filtre uniquement les rouges ou les oranges demandés', () => {
    const learners = [learner('ROUGE', 'rouge', 2), learner('ORANGE', 'orange', 12), learner('VERT', 'vert', 30)]
    expect(filterLearnersByRisk(learners, 'rouge').map(({ apprenant_id }) => apprenant_id)).toEqual(['ROUGE'])
    expect(filterLearnersByRisk(learners, 'orange').map(({ apprenant_id }) => apprenant_id)).toEqual(['ORANGE'])
  })

  it('Priorité classe les rouges avant les oranges et, à risque égal, par inactivité décroissante', () => {
    const result = sortLearners([
      learner('ORANGE', 'orange', 12),
      learner('ROUGE-2', 'rouge', 2),
      learner('ROUGE-14', 'rouge', 14),
      learner('ROUGE-8', 'rouge', 8),
    ], 'priority')

    expect(result.map(({ apprenant_id }) => apprenant_id)).toEqual(['ROUGE-14', 'ROUGE-8', 'ROUGE-2', 'ORANGE'])
  })

  it('trie par inactivité, absences et progression sans muter le tableau reçu', () => {
    const learners = [
      { id: 'A', name: 'A', riskLevel: 'rouge', daysSinceLastConnection: 3, absences: 1, progress: 50 },
      { id: 'B', name: 'B', riskLevel: 'orange', daysSinceLastConnection: 9, absences: 5, progress: 70 },
      { id: 'C', name: 'C', riskLevel: 'rouge', daysSinceLastConnection: 6, absences: 3, progress: 20 },
    ]

    expect(sortLearners(learners, 'inactivity').map(({ id }) => id)).toEqual(['B', 'C', 'A'])
    expect(sortLearners(learners, 'absences').map(({ id }) => id)).toEqual(['B', 'C', 'A'])
    expect(sortLearners(learners, 'progress').map(({ id }) => id)).toEqual(['C', 'A', 'B'])
    expect(learners.map(({ id }) => id)).toEqual(['A', 'B', 'C'])
  })
})
