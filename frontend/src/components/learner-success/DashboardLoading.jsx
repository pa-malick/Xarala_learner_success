export default function DashboardLoading() {
  return (
    <section className="dashboard-loading" aria-label="Chargement du suivi" aria-busy="true">
      <span className="sr-only">Chargement du suivi</span>
      <div className="dashboard-loading__stats">
        {[1, 2, 3].map((item) => <span key={item} className="dashboard-loading__block" />)}
      </div>
      <div className="dashboard-loading__list">
        {[1, 2, 3].map((item) => <span key={item} className="dashboard-loading__row" />)}
      </div>
    </section>
  )
}
