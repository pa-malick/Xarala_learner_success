import LearnerCard from './LearnerCard'

export default function LearnerList({ learners, detailState }) {
  return (
    <div className="learner-list" role="table" aria-label="Apprenants à prioriser">
      <div className="learner-list__head" role="row">
        <span role="columnheader">Apprenant</span>
        <span role="columnheader">Risque</span>
        <span role="columnheader">Signaux</span>
        <span role="columnheader">Progression</span>
        <span role="columnheader"><span className="sr-only">Action</span></span>
      </div>
      <div className="learner-list__body" role="rowgroup">
        {learners.map((learner) => <LearnerCard key={learner.id} learner={learner} detailState={detailState} />)}
      </div>
    </div>
  )
}
