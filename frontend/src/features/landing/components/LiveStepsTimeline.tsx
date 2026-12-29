import { useState } from 'react'
import { Icon, ICONS } from '../../../components/icons'
import { LIVE_STEPS } from '../../../constants/site'

export function LiveStepsTimeline() {
  const [activeStepIdx, setActiveStepIdx] = useState(1)
  const activeLiveStep = LIVE_STEPS[activeStepIdx]

  return (
    <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 sm:pb-24">
      <div className="text-center">
        <h2 className="text-3xl font-bold tracking-tight text-ink sm:text-5xl">
          Live in four steps
        </h2>
        <p className="mx-auto mt-3 max-w-md text-sm text-muted sm:text-base">
          What happens between creating your account and your first settled payment.
        </p>
      </div>

      {/* Floating step preview card */}
      <div className="mx-auto mt-12 flex max-w-md flex-col items-center">
        <div className="w-full rounded-2xl border border-[#33461F] bg-[#12260A] p-5 text-left text-[#F4FAEB] shadow-xl">
          <div className="flex items-center justify-between text-xs text-[#A9BCA0]">
            <div className="flex gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[#33461F]" />
              <span className="h-2 w-2 rounded-full bg-[#33461F]" />
              <span className="h-2 w-2 rounded-full bg-[#9FE870]" />
            </div>
            <span className="font-mono">{activeLiveStep.badge}</span>
          </div>
          <p className="mt-4 font-mono text-sm font-bold text-[#9FE870]">{activeLiveStep.line1}</p>
        </div>

        <div className="-mt-4 flex max-w-full items-center gap-3 rounded-2xl border border-[#E6EAE4] bg-[#FDFDFC] px-3.5 py-2 shadow-lg sm:rounded-full sm:px-4 sm:py-2.5">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
            <Icon d={ICONS.check} className="h-3.5 w-3.5" />
          </span>
          <div className="text-left">
            <p className="text-xs font-bold text-[#163300]">{activeLiveStep.toastTitle}</p>
            <p className="font-mono text-[10px] text-[#45553B]">{activeLiveStep.toastSub}</p>
          </div>
        </div>
      </div>

      {/* 4 clickable timeline milestones */}
      <div className="relative mt-14 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-4">
        <div
          aria-hidden
          className="absolute left-0 right-0 top-2.5 hidden h-0.5 bg-line lg:block"
        />
        {LIVE_STEPS.map((step, idx) => {
          const active = idx === activeStepIdx
          const completed = idx <= activeStepIdx
          return (
            <button
              key={step.step}
              type="button"
              onClick={() => setActiveStepIdx(idx)}
              className="relative flex flex-col items-start text-left"
            >
              <span
                className={`relative z-10 flex h-5 w-5 items-center justify-center rounded-full border-2 transition-colors ${
                  active
                    ? 'scale-110 border-moss bg-lime'
                    : completed
                      ? 'border-moss bg-[#163300] dark:border-lime dark:bg-lime'
                      : 'border-line bg-paper'
                }`}
              >
                {completed && !active && (
                  <Icon d={ICONS.check} className="h-3 w-3 text-[#9FE870] dark:text-on-lime" />
                )}
              </span>
              <span className="mt-4 font-mono text-xs font-bold text-moss dark:text-lime">
                {step.step}
              </span>
              <h3
                className={`mt-1 text-base font-bold tracking-tight ${
                  active ? 'text-ink' : 'text-muted'
                }`}
              >
                {step.title}
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted sm:text-sm">{step.body}</p>
            </button>
          )
        })}
      </div>
    </section>
  )
}
