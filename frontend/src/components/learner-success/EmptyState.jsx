export default function EmptyState({ title, description, action, role = 'status' }) {
  return (
    <div className="empty-state" role={role}>
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {action}
    </div>
  )
}
