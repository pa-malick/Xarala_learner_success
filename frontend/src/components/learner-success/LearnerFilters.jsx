import CohortSelector from './CohortSelector'

export default function LearnerFilters({ cohorts, cohort, risk, sort, onCohortChange, onRiskChange, onSortChange }) {
  return (
    <section className="dashboard-controls" aria-labelledby="filters-title">
      <h2 id="filters-title">Filtres</h2>
      <div className="dashboard-controls__fields">
        <CohortSelector cohorts={cohorts} value={cohort} onChange={onCohortChange} />
        <div className="cohort-selector">
          <label htmlFor="risk-selector">Risque</label>
          <select id="risk-selector" value={risk} onChange={(event) => onRiskChange(event.target.value)}>
            <option value="all">Tous les signalés</option>
            <option value="rouge">Rouge</option>
            <option value="orange">Orange</option>
          </select>
        </div>
        <div className="cohort-selector">
          <label htmlFor="sort-selector">Trier par</label>
          <select id="sort-selector" value={sort} onChange={(event) => onSortChange(event.target.value)}>
            <option value="priority">Priorité</option>
            <option value="inactivity">Inactivité</option>
            <option value="absences">Absences</option>
            <option value="progress">Progression</option>
          </select>
        </div>
      </div>
    </section>
  )
}
