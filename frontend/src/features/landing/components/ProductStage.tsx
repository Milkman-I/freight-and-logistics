import { useEffect, useState } from 'react'
import { PRODUCT_STAGES } from '../../../constants/site'
import { getFxMarkets } from '../../../services/api'

type StageId = (typeof PRODUCT_STAGES)[number]['id']

export function ProductStage({ onCta }: { onCta: () => void }) {
  const [activeId, setActiveId] = useState<StageId>('collect')
  const [usdEurRate, setUsdEurRate] = useState<number>(0.9214)

  useEffect(() => {
    let cancelled = false
    void getFxMarkets()
      .then((markets) => {
        if (cancelled) return
        const direct = markets.find((m) => m.pair?.toUpperCase() === 'USD/EUR')
        if (direct && Number.isFinite(direct.rate) && direct.rate > 0) {
          setUsdEurRate(direct.rate)
          return
        }
        const inverse = markets.find((m) => m.pair?.toUpperCase() === 'EUR/USD')
        if (inverse && Number.isFinite(inverse.rate) && inverse.rate > 0) {
          setUsdEurRate(1 / inverse.rate)
        }
      })
      .catch(() => null)
    return () => {
      cancelled = true
    }
  }, [])

  const activeStage = PRODUCT_STAGES.find((s) => s.id === activeId) ?? PRODUCT_STAGES[0]

  const stageBg: Record<StageId, string> = {
    collect: 'bg-[#E9F5DF]',
    hold: 'bg-[#163300]',
    convert: 'bg-[#9FE870]',
    payout: 'bg-[#12260A]',
  }

  return (
    <section id="products" className="mx-auto max-w-6xl px-6 py-20 sm:py-28">
      <h2 className="text-center text-4xl font-black uppercase tracking-[-0.04em] text-[#163300] sm:text-5xl">
        USE F&amp;L TO
      </h2>

      <div className="mt-12 grid grid-cols-1 items-center gap-10 lg:mt-16 lg:grid-cols-12 lg:gap-16">
        {/* Left interactive stage list + copy */}
        <div className="lg:col-span-5">
          <div className="flex flex-col items-start gap-1">
            {PRODUCT_STAGES.map((stage) => {
              const isActive = stage.id === activeId
              return (
                <button
                  key={stage.id}
                  type="button"
                  onClick={() => setActiveId(stage.id)}
                  className={`text-left text-4xl font-black uppercase leading-[0.94] tracking-[-0.04em] transition-colors sm:text-5xl lg:text-[54px] ${
                    isActive ? 'text-[#5B8A1E]' : 'text-[#163300]/18 hover:text-[#163300]/45'
                  }`}
                >
                  {stage.word}
                </button>
              )
            })}
          </div>

          <h3 className="mt-8 text-xl font-bold tracking-tight text-[#163300] sm:text-2xl">
            {activeStage.title}
          </h3>
          <p className="mt-3 text-sm leading-relaxed text-[#45553B] sm:text-base">
            {activeStage.body}
          </p>
          <button
            type="button"
            onClick={onCta}
            className="mt-7 inline-flex h-11 items-center rounded-full bg-[#163300] px-7 text-xs font-bold uppercase tracking-[0.1em] text-[#9FE870] transition-transform hover:-translate-y-0.5"
          >
            {activeStage.ctaLabel}
          </button>
        </div>

        {/* Right visual showcase canvas */}
        <div className="lg:col-span-7">
          <div
            className={`relative flex min-h-[380px] items-center justify-center overflow-hidden rounded-[40px] p-6 transition-colors duration-300 sm:min-h-[460px] sm:p-10 ${stageBg[activeId]}`}
          >
            {activeId === 'collect' && (
              <div className="relative w-full max-w-sm">
                <div className="rounded-3xl border border-[#E6EAE4] bg-[#FDFDFC]/90 p-5 shadow-[0_14px_34px_rgba(22,51,0,0.07)]">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#E9F5DF] text-sm font-extrabold text-[#163300]">
                        $
                      </span>
                      <div>
                        <p className="text-sm font-bold text-[#163300]">USD Checking</p>
                        <p className="text-[11px] font-medium text-[#45553B]">ACH · Fedwire</p>
                      </div>
                    </div>
                    <span className="font-mono text-xs font-bold text-[#5B8A1E]">021000021</span>
                  </div>
                </div>

                <div className="-mt-3 ml-3 rounded-3xl border border-[#E6EAE4] bg-[#FDFDFC] p-6 shadow-[0_24px_48px_rgba(22,51,0,0.12)] sm:ml-6">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-[#163300] text-base font-extrabold text-[#9FE870]">
                        €
                      </span>
                      <div>
                        <p className="text-base font-bold text-[#163300]">EUR Named IBAN</p>
                        <p className="text-xs font-medium text-[#45553B]">
                          SEPA Instant · Verified
                        </p>
                      </div>
                    </div>
                    <span className="rounded-full bg-[#E9F5DF] px-2.5 py-1 text-[10px] font-bold text-[#163300]">
                      Active
                    </span>
                  </div>
                  <div className="mt-6 border-t border-[#E6EAE4] pt-4">
                    <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#45553B]">
                      IBAN
                    </p>
                    <p className="mt-1 font-mono text-base font-bold tracking-wider text-[#163300]">
                      DE89 •••• •••• 0130
                    </p>
                  </div>
                </div>
              </div>
            )}

            {activeId === 'hold' && (
              <div className="relative w-full max-w-md pb-7">
                <div className="rounded-3xl bg-[#FDFDFC] p-6 shadow-[0_24px_60px_rgba(0,0,0,0.28)]">
                  <div className="flex items-center justify-between border-b border-[#E6EAE4] pb-4">
                    <span className="text-sm font-bold text-[#163300]">Settlement Vault</span>
                    <span className="font-mono text-xs font-semibold text-[#45553B]">
                      0x71cE…9a4F
                    </span>
                  </div>
                  <div className="divide-y divide-[#E6EAE4]">
                    {[
                      { badge: '$', asset: 'USDC', sub: 'Base Mainnet', bal: '12,980.00' },
                      { badge: '€', asset: 'EURC', sub: 'Base Mainnet', bal: '3,200.00' },
                      { badge: 'US', asset: 'USD', sub: 'Virtual Checking', bal: '48,250.00' },
                    ].map((row) => (
                      <div key={row.asset} className="flex items-center justify-between py-3.5">
                        <div className="flex items-center gap-3">
                          <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#163300] text-xs font-extrabold text-[#9FE870]">
                            {row.badge}
                          </span>
                          <div>
                            <p className="text-sm font-bold text-[#163300]">{row.asset}</p>
                            <p className="text-[11px] text-[#45553B]">{row.sub}</p>
                          </div>
                        </div>
                        <span className="font-mono text-base font-extrabold tabular-nums text-[#163300]">
                          {row.bal}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="absolute bottom-0 right-2 inline-flex items-center gap-2.5 rounded-full border border-[#33461F] bg-[#0E1F03] px-4 py-2.5 text-xs font-bold text-[#F4FAEB] shadow-xl">
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#9FE870] text-[11px] font-black text-[#163300]">
                    ✓
                  </span>
                  Only your keys &amp; policy can sign
                </div>
              </div>
            )}

            {activeId === 'convert' && (
              <div className="relative w-full max-w-sm space-y-3">
                <div className="rounded-3xl bg-[#FDFDFC] p-5 shadow-[0_18px_40px_rgba(22,51,0,0.14)]">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-[0.12em] text-[#45553B]">
                      From · USD Checking
                    </span>
                    <span className="rounded-full bg-[#E9F5DF] px-2.5 py-0.5 text-[11px] font-bold text-[#163300]">
                      0% markup
                    </span>
                  </div>
                  <p className="mt-2 font-mono text-2xl font-extrabold tabular-nums text-[#163300]">
                    $10,000.00
                  </p>
                </div>

                <div className="relative z-10 -my-2 flex justify-center">
                  <span className="flex h-10 w-10 items-center justify-center rounded-full border-4 border-[#9FE870] bg-[#163300] text-sm font-black text-[#9FE870]">
                    ⇅
                  </span>
                </div>

                <div className="rounded-3xl bg-[#FDFDFC] p-5 shadow-[0_18px_40px_rgba(22,51,0,0.14)]">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold uppercase tracking-[0.12em] text-[#45553B]">
                      To · Base EURC
                    </span>
                    <span className="font-mono text-xs font-bold text-[#5B8A1E]">
                      1 USD = {usdEurRate.toFixed(4)} EUR
                    </span>
                  </div>
                  <p className="mt-2 font-mono text-2xl font-extrabold tabular-nums text-[#163300]">
                    €
                    {(10_000 * usdEurRate).toLocaleString('en-US', {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </p>
                </div>

                <div className="mx-auto w-fit rounded-full bg-[#163300] px-4 py-1.5 text-[11px] font-bold text-[#9FE870]">
                  Rate locked · 0% F&amp;L markup · 120s
                </div>
              </div>
            )}

            {activeId === 'payout' && (
              <div className="flex w-full max-w-md flex-col items-center gap-6">
                <div className="flex items-center gap-3 rounded-full border border-[#33461F] bg-[#163300] px-5 py-3 shadow-lg">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#9FE870] text-xs font-black text-[#163300]">
                    F&amp;L
                  </span>
                  <div className="text-left">
                    <p className="text-xs font-bold text-[#F4FAEB]">Treasury Dispatch</p>
                    <p className="text-[11px] text-[#A9BCA0]">Idempotent multi-rail router</p>
                  </div>
                </div>

                <div className="grid w-full grid-cols-2 gap-3.5">
                  {[
                    { code: 'US', rail: 'US · ACH', eta: 'Same day' },
                    { code: 'EU', rail: 'EU · SEPA', eta: 'Instant' },
                    { code: '0x', rail: 'Base · 0x', eta: '< 5 sec' },
                    { code: 'FW', rail: 'Fedwire', eta: 'Wire rail' },
                  ].map((dest) => (
                    <div
                      key={dest.rail}
                      className="flex items-center justify-between rounded-2xl border border-[#33461F] bg-[#163300]/90 px-4 py-3.5"
                    >
                      <div className="flex items-center gap-2.5">
                        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[#E9F5DF]/12 text-[11px] font-bold text-[#9FE870]">
                          {dest.code}
                        </span>
                        <div>
                          <p className="text-xs font-bold text-[#F4FAEB]">{dest.rail}</p>
                          <p className="text-[10px] text-[#A9BCA0]">{dest.eta}</p>
                        </div>
                      </div>
                      <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#9FE870] text-[10px] font-black text-[#163300]">
                        ✓
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
