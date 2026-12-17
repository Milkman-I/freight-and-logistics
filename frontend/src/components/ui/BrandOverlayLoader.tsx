export function BrandOverlayLoader({
  visible,
  routeKey = '',
}: {
  visible: boolean
  routeKey?: string
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-hidden={!visible}
      aria-label="Loading F&L"
      className={`fixed inset-0 z-50 flex flex-col items-center justify-center bg-[#163300] transition-opacity duration-200 ${
        visible ? 'opacity-100' : 'pointer-events-none opacity-0'
      }`}
      style={{
        backgroundImage:
          'radial-gradient(50% 50% at 50% 45%, rgba(159,232,112,0.14) 0%, rgba(22,51,0,0) 72%)',
      }}
    >
      <div
        key={routeKey}
        className="fl-logo-rise flex items-baseline gap-0.5 text-4xl font-black tracking-tight sm:text-5xl"
      >
        <span className="text-[#E9F5DF]">F</span>
        <span className="text-[#9FE870]">&amp;</span>
        <span className="text-[#E9F5DF]">L</span>
        <span
          className="fl-dot-pulse ml-2.5 inline-block h-3 w-3 rounded-full bg-[#9FE870]"
          aria-hidden
        />
      </div>

      <div className="mt-6 h-1 w-28 overflow-hidden rounded-full bg-[#33461F]">
        <div className="fl-loader-bar h-full w-1/2 rounded-full bg-[#9FE870]" />
      </div>
    </div>
  )
}
