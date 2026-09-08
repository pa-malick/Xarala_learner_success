export default function BrandLogo({ compact = false }) {
  return (
    <span className="brand-logo" aria-label="Xarala">
      <svg className="brand-logo__mark" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M4 4h6l2 5 2-5h6l-5.2 8L20 20h-6l-2-5-2 5H4l5.2-8L4 4Z" />
      </svg>
      {!compact && <span className="brand-logo__wordmark">xarala</span>}
    </span>
  )
}
