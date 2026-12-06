/* ============================================================
   F&L components — icons (src/components/icons.tsx)
   Shared stroke-icon primitives (1.75px stroke, round caps — DS §6).
   ============================================================ */

export function Icon({
  d,
  className = 'h-5 w-5',
}: {
  d: string | readonly string[]
  className?: string
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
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
