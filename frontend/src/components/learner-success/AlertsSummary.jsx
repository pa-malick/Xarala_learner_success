export default function AlertsSummary({ alerts, loading, error }) {
  return (
    <section className="alerts-summary" aria-labelledby="alerts-summary-title" aria-busy={loading}>
      <div className="alerts-summary__heading">
        <div><p className="eyebrow">Suivi des signalements</p><h2 id="alerts-summary-title">Alertes ouvertes</h2></div>
        {alerts?.open > 0 && <span className="status-badge status-badge--temporary">À traiter</span>}
      </div>
      {loading && <p className="alerts-summary__message">Chargement des alertes…</p>}
      {error && <p className="alerts-summary__message alerts-summary__message--error" role="status">Les alertes ne sont pas disponibles pour le moment.</p>}
      {alerts?.open === 0 && <p className="alerts-summary__message">Aucune alerte ouverte actuellement.</p>}
      {alerts?.open > 0 && <div className="alerts-summary__metrics"><div><span>À traiter</span><strong>{alerts.open}</strong></div><div><span>Dont critiques</span><strong>{alerts.critical}</strong></div></div>}
      {!loading && !error && alerts?.open > 0 && <p className="alerts-summary__description">Cas récemment détectés ou aggravés nécessitant une attention.</p>}
    </section>
  )
}
