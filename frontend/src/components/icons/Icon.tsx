/* ============================================================
   F&L components — icons (src/components/icons/Icon.tsx)
   Shared stroke-icon primitives (1.75px default stroke, round caps).
   ============================================================ */

export function Icon({
  d,
  className = 'h-5 w-5',
  strokeWidth = 1.75,
}: {
  d: string | readonly string[]
  className?: string
  strokeWidth?: number
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      {(Array.isArray(d) ? d : [d]).map((p, i) => (
        <path key={i} d={p} />
      ))}
    </svg>
  )
}
