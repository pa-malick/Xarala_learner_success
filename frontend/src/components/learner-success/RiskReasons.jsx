import RiskReasonItem from './RiskReasonItem'

export default function RiskReasons({ reasons }) {
  return (
    <section className="risk-reasons" aria-labelledby="risk-reasons-title">
      <div className="section-card__heading"><div><p className="eyebrow">Signaux de vigilance</p><h2 id="risk-reasons-title">Pourquoi cet apprenant est signalé ?</h2></div></div>
      {reasons?.length > 0 ? <ul>{reasons.map((reason) => <RiskReasonItem key={`${reason.code}-${reason.libelle}`} reason={reason} />)}</ul> : <div className="section-empty" role="status">Aucun signal de risque n’est disponible pour cet apprenant.</div>}
    </section>
  )
}
