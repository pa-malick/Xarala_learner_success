export const INTERVENTION_CAUSES = [
  { value: 'financiere', label: 'Financière' },
  { value: 'technique', label: 'Technique' },
  { value: 'personnelle', label: 'Personnelle' },
  { value: 'familiale', label: 'Familiale' },
  { value: 'motivationnelle', label: 'Motivationnelle' },
  { value: 'autre', label: 'Autre' },
]

export function formatInterventionCause(cause) {
  return INTERVENTION_CAUSES.find((item) => item.value === cause)?.label ?? cause
}
