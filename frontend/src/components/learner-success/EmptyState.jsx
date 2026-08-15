export default function EmptyState({ title, description, action }) {
  return (
    <div className="empty-state" role="status">
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {action}
    </div>
  )
}
