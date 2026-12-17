import { useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import { COST_LESS_ITEMS } from '../../../constants/site'

export function CostLessSection() {
  const [activeCostIdx, setActiveCostIdx] = useState(0)

  return (
    <section className="mx-auto max-w-6xl px-4 pb-16 pt-6 sm:px-6 sm:pb-24 sm:pt-8">
      <div className="max-w-2xl">
        <h2 className="flex items-start gap-3 text-3xl font-bold tracking-tight text-[#163300] sm:text-4xl">
          <span className="mt-3 h-3 w-3 shrink-0 rounded-full bg-[#163300]" aria-hidden />
          <span>Global payments that cost less to run</span>
        </h2>
        <p className="mt-3 text-sm leading-relaxed text-[#45553B] sm:text-base">
          No cash trapped in regional accounts. Every fee locked upfront before you confirm. One
          unified platform instead of five fragmented banking providers.
        </p>
      </div>

      <div className="mt-12 grid grid-cols-1 items-center gap-12 lg:grid-cols-12">
        {/* Left 6-item hairline list */}
        <div className="min-w-0 divide-y divide-[#E6EAE4] border-y border-[#E6EAE4] lg:col-span-6">
          {COST_LESS_ITEMS.map((item, idx) => {
            const isActive = idx === activeCostIdx
            return (
              <button
                key={item.num}
                type="button"
                onClick={() => setActiveCostIdx(idx)}
                className="flex w-full items-start gap-5 py-5 text-left transition-colors"
              >
                <span className="pt-1 font-mono text-xs font-bold text-[#45553B]">{item.num}</span>
                <div>
                  <h3
                    className={`text-base font-bold tracking-tight transition-colors sm:text-lg ${
                      isActive ? 'text-[#5B8A1E]' : 'text-[#163300]'
                    }`}
                  >
                    {item.title}
                  </h3>
                  <p className="mt-1 text-sm leading-relaxed text-[#45553B]">{item.body}</p>
                </div>
              </button>
            )
          })}
        </div>

        {/* Right layered Lime Voltage collage */}
        <div className="grid min-w-0 grid-cols-1 gap-3.5 sm:grid-cols-2 sm:gap-4 lg:col-span-6">
          <div className="flex flex-col justify-between rounded-[24px] bg-[#E9F5DF] p-5 text-[#163300] sm:rounded-[28px] sm:p-6">
            <div className="flex items-center justify-between">
              <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#5B8A1E]">
                01 · Unified
              </p>
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#FDFDFC] text-[#163300]">
                <Icon d={ICONS.layers} className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-6 text-2xl font-extrabold leading-tight sm:mt-8">One platform</p>
          </div>

          <div className="rounded-[24px] bg-[#163300] p-5 text-[#F4FAEB] sm:rounded-[28px] sm:p-6">
            <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#9FE870]">One API</p>
            <ul className="mt-4 space-y-2 text-xs font-semibold text-[#E9F5DF]">
              <li className="flex items-center gap-2 rounded-lg bg-[#1A2E0E] px-3 py-1.5">
                <Icon d={ICONS.arrowDown} className="h-3.5 w-3.5 text-[#9FE870]" />
                <span>Collect</span>
              </li>
              <li className="flex items-center gap-2 rounded-lg bg-[#1A2E0E] px-3 py-1.5">
                <Icon d={ICONS.vault} className="h-3.5 w-3.5 text-[#9FE870]" />
                <span>Hold</span>
              </li>
              <li className="flex items-center gap-2 rounded-lg bg-[#1A2E0E] px-3 py-1.5">
                <Icon d={ICONS.swapHorizontal} className="h-3.5 w-3.5 text-[#9FE870]" />
                <span>Convert</span>
              </li>
              <li className="flex items-center gap-2 rounded-lg bg-[#1A2E0E] px-3 py-1.5">
                <Icon d={ICONS.outArrow} className="h-3.5 w-3.5 text-[#9FE870]" />
                <span>Pay out</span>
              </li>
            </ul>
          </div>

          <div className="flex flex-col justify-between rounded-[24px] bg-[#9FE870] p-5 text-[#163300] sm:rounded-[28px] sm:p-6">
            <div className="flex items-center justify-between">
              <p className="text-[11px] font-bold uppercase tracking-[0.14em]">Rails</p>
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                <Icon d={ICONS.globe} className="h-4 w-4" />
              </span>
            </div>
            <p className="mt-4 text-lg font-extrabold leading-snug">
              ACH · Fedwire · SEPA · USDC · EURC · Base
            </p>
          </div>

          <div className="flex flex-col justify-between rounded-[24px] border border-[#E6EAE4] bg-[#FDFDFC] p-5 shadow-[0_18px_45px_rgba(22,51,0,0.08)] sm:rounded-[28px] sm:p-6">
            <div className="flex items-center justify-between">
              <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                <Icon d={ICONS.check} className="h-4 w-4" />
              </span>
              <span className="rounded-full bg-[#E9F5DF] px-2.5 py-0.5 text-[11px] font-bold text-[#163300]">
                Instant
              </span>
            </div>
            <div className="mt-6">
              <p className="text-lg font-extrabold text-[#163300]">Payout settled</p>
              <p className="mt-0.5 text-xs font-medium text-[#45553B]">
                KYC &amp; KYB verified · 0% markup
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
