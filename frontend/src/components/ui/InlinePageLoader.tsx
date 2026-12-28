export function InlinePageLoader() {
  return (
    <div
      role="status"
      aria-label="Loading"
      className="flex min-h-[60vh] items-center justify-center bg-paper"
    >
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-line border-t-moss motion-reduce:animate-none dark:border-t-lime" />
    </div>
  )
}
