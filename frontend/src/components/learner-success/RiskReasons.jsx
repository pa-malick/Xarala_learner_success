import RiskReasonItem from './RiskReasonItem'

export default function RiskReasons({ reasons }) {
  return (
    <section className="risk-reasons" aria-labelledby="risk-reasons-title">
      <h2 id="risk-reasons-title">Pourquoi cet apprenant est signalé ?</h2>
      <p>Les signaux ci-dessous proviennent des données de suivi de l’apprenant.</p>
      <ul>{reasons.map((reason) => <RiskReasonItem key={`${reason.code}-${reason.libelle}`} reason={reason} />)}</ul>
    </section>
  )
}
