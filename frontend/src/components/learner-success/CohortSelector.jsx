export default function CohortSelector({ cohorts, value, onChange, disabled = false }) {
  return (
    <div className="cohort-selector">
      <label htmlFor="cohort-selector">Cohorte</label>
      <select id="cohort-selector" value={value} onChange={(event) => onChange(event.target.value)} disabled={disabled}>
        <option value="">Toutes les cohortes</option>
        {cohorts.map((cohort) => <option key={cohort} value={cohort}>{cohort}</option>)}
      </select>
    </div>
  )
}
