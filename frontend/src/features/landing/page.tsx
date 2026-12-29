/*
  features/landing — OpenDue-inspired public home page in F&L Lime Voltage palette.
  Sections: sticky pill navbar, uppercase hero, rail marquee, 4-stage product menu,
  cost-less bento list, deep-forest corridor globe, metrics ticker, use-case grid,
  Personal/Business cards, security showcase, 4-step timeline, curved CTA & dark footer.
*/

import { useNavigate } from 'react-router-dom'
import { Icon, ICONS } from '../../components/icons'
import { SiteFooter } from '../../components/layout/SiteFooter'
import { SiteHeader } from '../../components/layout/SiteHeader'
import { RAIL_PILLS, TICKER_METRICS } from '../../constants/site'
import { AccountTiersSection } from './components/AccountTiersSection'
import { CorridorGlobe } from './components/CorridorGlobe'
import { CostLessSection } from './components/CostLessSection'
import { LiveStepsTimeline } from './components/LiveStepsTimeline'
import { ProductStage } from './components/ProductStage'
import { SecuritySection } from './components/SecuritySection'
import { UseCasesSection } from './components/UseCasesSection'

export function Landing() {
  const navigate = useNavigate()
  const goAuth = (mode: 'login' | 'signup') => navigate(mode === 'login' ? '/login' : '/signup')

  return (
    <main className="min-h-screen overflow-x-clip bg-paper text-ink">
      {/* 1. Sticky Top Navigation */}
      <SiteHeader />

      {/* 2. Full-Viewport Centered Hero Section */}
      <section
        id="top"
        className="mx-auto flex max-w-7xl flex-col items-center justify-center px-4 py-14 text-center sm:min-h-[calc(100svh-76px)] sm:px-6 sm:py-16"
      >
        <h1 className="mx-auto max-w-6xl text-[clamp(2.25rem,9vw,7.4rem)] font-black uppercase leading-[0.93] tracking-[-0.045em] text-ink">
          GLOBAL PAYMENT
          <br />
          INFRASTRUCTURE.
          <br />
          <span className="text-moss dark:text-lime">ONE PLATFORM.</span>
        </h1>

        <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-muted sm:mt-8 sm:text-xl">
          Open named USD checking and European IBAN accounts for individuals or freight businesses.
          Collect locally on ACH, Wire, and SEPA — settle to your wallet or pay out worldwide.
        </p>

        <div className="mt-7 flex justify-center sm:mt-10">
          <button
            type="button"
            onClick={() => goAuth('signup')}
            className="inline-flex h-13 items-center gap-2 rounded-full bg-[#163300] px-9 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5 dark:bg-lime dark:text-on-lime"
          >
            <span>Open your account</span>
            <Icon d={ICONS.arrowRight} className="h-3.5 w-3.5" />
          </button>
        </div>
      </section>

      {/* 3. Horizontal Rail Pill Marquee */}
      <section
        aria-label="Supported payment rails"
        className="fl-marquee-wrap overflow-hidden py-4"
      >
        <div className="fl-marquee-track flex w-max gap-3.5">
          {[...RAIL_PILLS, ...RAIL_PILLS].map((pill, idx) => (
            <div
              key={`${pill.label}-${idx}`}
              className="flex h-12 items-center gap-2.5 rounded-2xl border border-line/60 bg-fog px-5 text-sm font-bold tracking-tight text-muted"
            >
              {pill.flag ? (
                <img
                  src={pill.flag}
                  alt=""
                  aria-hidden
                  className="h-5 w-5 rounded-full object-cover ring-1 ring-line"
                />
              ) : (
                <Icon d={ICONS[pill.icon ?? 'check']} className="h-4 w-4 shrink-0 text-moss dark:text-lime" />
              )}
              <span>{pill.label}</span>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Interactive 4-Stage Product Menu (COLLECT / HOLD / CONVERT / PAY OUT) */}
      <ProductStage onCta={() => goAuth('signup')} />

      {/* 5. "Global payments that cost less to run" Section */}
      <CostLessSection />

      {/* 6. Full-Bleed Deep-Forest Corridor Globe */}
      <CorridorGlobe />

      {/* 7. Horizontal Numbers Ticker */}
      <section
        aria-label="Platform metrics"
        className="fl-marquee-wrap overflow-hidden border-b border-line bg-paper py-5 sm:py-7"
      >
        <div className="fl-marquee-track-slow flex w-max items-center gap-8">
          {[...TICKER_METRICS, ...TICKER_METRICS].map((metric, idx) => (
            <div key={`${metric.label}-${idx}`} className="flex items-center gap-8">
              <div className="flex items-baseline gap-2.5 whitespace-nowrap text-xl sm:text-3xl">
                <span className="font-extrabold tracking-tight text-ink tabular-nums">
                  {metric.value}
                </span>
                <span className="font-normal text-muted">{metric.label}</span>
              </div>
              <span className="h-2 w-2 rounded-full bg-moss dark:bg-lime" aria-hidden />
            </div>
          ))}
        </div>
      </section>

      {/* 8. Floating Badges Centerpiece + 3x2 Use-Case Grid */}
      <UseCasesSection onSignup={() => goAuth('signup')} />

      {/* 9. Personal & Business Giant Rounded Cards */}
      <AccountTiersSection onSignup={() => goAuth('signup')} />

      {/* 10. Security & Compliance Statement */}
      <SecuritySection />

      {/* 11. "Live in four steps" Interactive Horizontal Timeline */}
      <LiveStepsTimeline />

      {/* 12. Curved-Bottom Closing CTA + Multi-Column Dark Footer */}
      <div className="bg-[#12260A]">
        <section className="rounded-b-[32px] bg-paper px-4 py-16 text-center sm:rounded-b-[64px] sm:px-6 sm:py-28">
          <div className="mx-auto max-w-4xl">
            <h2 className="text-[clamp(2.1rem,7.5vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-ink">
              MOVE MONEY
              <br />
              WITHOUT BORDERS
            </h2>
            <p className="mx-auto mt-5 max-w-md text-sm leading-relaxed text-muted sm:text-base">
              Open named USD &amp; EUR accounts in minutes, verify once, and settle globally to your
              wallet.
            </p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() => goAuth('signup')}
                className="inline-flex h-12 items-center gap-2 rounded-full bg-[#163300] px-8 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5 dark:bg-lime dark:text-on-lime"
              >
                <span>Open account</span>
                <Icon d={ICONS.arrowRight} className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => goAuth('login')}
                className="inline-flex h-12 items-center rounded-full border border-line bg-fog px-8 text-xs font-bold uppercase tracking-[0.12em] text-ink transition-colors hover:bg-spring"
              >
                Sign in
              </button>
            </div>
          </div>
        </section>

        <SiteFooter />
      </div>
    </main>
  )
}
