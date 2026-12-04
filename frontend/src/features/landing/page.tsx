/*
  features/landing — OpenDue-inspired public home page in F&L Lime Voltage palette.
  Sections: sticky pill navbar, uppercase hero, rail marquee, 4-stage product menu,
  cost-less bento list, deep-forest corridor globe, metrics ticker, use-case grid,
  Personal/Business cards, security showcase, 4-step timeline, curved CTA & dark footer.
*/

import { useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { useNavigate } from 'react-router-dom'
import emeraldMoonrise from '../../assets/emerald-moonrise.png'
import { SiteFooter } from '../../components/SiteFooter'
import { SiteHeader } from '../../components/SiteHeader'
import {
  ACCOUNT_TIERS,
  COST_LESS_ITEMS,
  LIVE_STEPS,
  RAIL_PILLS,
  TICKER_METRICS,
  USE_CASE_CARDS,
} from '../../constants/site'
import { CorridorGlobe } from './components/CorridorGlobe'
import { ProductStage } from './components/ProductStage'

export function Landing({ session }: { session: Session | null }) {
  const navigate = useNavigate()
  const [activeCostIdx, setActiveCostIdx] = useState(0)
  const [activeStepIdx, setActiveStepIdx] = useState(1)

  const goAuth = (mode: 'login' | 'signup') =>
    navigate(session ? '/app' : mode === 'login' ? '/login' : '/signup')

  const activeLiveStep = LIVE_STEPS[activeStepIdx]

  return (
    <main className="page-enter min-h-screen overflow-x-clip bg-[#FDFDFC] text-[#163300]">
      {/* 1. Sticky OpenDue-style Top Navigation */}
      <SiteHeader />

      {/* 2. Full-Viewport Centered Hero Section */}
      <section
        id="top"
        className="mx-auto flex min-h-[calc(100svh-76px)] max-w-7xl flex-col items-center justify-center px-6 pb-10 pt-16 text-center"
      >
        <h1 className="mx-auto max-w-6xl text-[clamp(3.1rem,8.4vw,7.4rem)] font-black uppercase leading-[0.91] tracking-[-0.045em] text-[#163300]">
          GLOBAL PAYMENT
          <br />
          INFRASTRUCTURE.
          <br />
          <span className="text-[#5B8A1E]">ONE PLATFORM.</span>
        </h1>

        <p className="mx-auto mt-8 max-w-2xl text-base leading-relaxed text-[#45553B] sm:text-xl">
          Open named USD checking and European IBAN accounts for individuals or freight businesses.
          Collect locally on ACH, Wire, and SEPA — settle on Base or pay out worldwide.
        </p>

        <div className="mt-10 flex justify-center">
          <button
            type="button"
            onClick={() => goAuth('signup')}
            className="inline-flex h-13 items-center rounded-full bg-[#163300] px-9 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5"
          >
            Open your account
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
              key={`${pill}-${idx}`}
              className="flex h-12 items-center gap-2.5 rounded-2xl bg-[#F3F5F0] px-6 text-sm font-bold tracking-tight text-[#45553B]"
            >
              <span className="h-2 w-2 rounded-full bg-[#5B8A1E]" aria-hidden />
              <span>{pill}</span>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Interactive 4-Stage Product Menu (COLLECT / HOLD / CONVERT / PAY OUT) */}
      <ProductStage onCta={() => goAuth('signup')} />

      {/* 5. "Global payments that cost less to run" Section */}
      <section className="mx-auto max-w-6xl px-6 pb-24 pt-8">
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
          <div className="divide-y divide-[#E6EAE4] border-y border-[#E6EAE4] lg:col-span-6">
            {COST_LESS_ITEMS.map((item, idx) => {
              const isActive = idx === activeCostIdx
              return (
                <button
                  key={item.num}
                  type="button"
                  onClick={() => setActiveCostIdx(idx)}
                  className="flex w-full items-start gap-5 py-5 text-left transition-colors"
                >
                  <span className="pt-1 font-mono text-xs font-bold text-[#45553B]">
                    {item.num}
                  </span>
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

          {/* Right layered 5-card Lime Voltage collage */}
          <div className="grid grid-cols-2 gap-4 lg:col-span-6">
            <div className="rounded-[28px] bg-[#E9F5DF] p-6 text-[#163300]">
              <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#5B8A1E]">
                01 · Unified
              </p>
              <p className="mt-8 text-2xl font-extrabold leading-tight">One platform</p>
            </div>

            <div className="rounded-[28px] bg-[#163300] p-6 text-[#F4FAEB]">
              <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#9FE870]">
                One API
              </p>
              <ul className="mt-4 space-y-2 text-xs font-semibold text-[#E9F5DF]">
                <li className="rounded-lg bg-[#1A2E0E] px-3 py-1.5">↓ Collect</li>
                <li className="rounded-lg bg-[#1A2E0E] px-3 py-1.5">◉ Hold</li>
                <li className="rounded-lg bg-[#1A2E0E] px-3 py-1.5">⇄ Convert</li>
                <li className="rounded-lg bg-[#1A2E0E] px-3 py-1.5">↗ Pay out</li>
              </ul>
            </div>

            <div className="rounded-[28px] bg-[#9FE870] p-6 text-[#163300]">
              <p className="text-[11px] font-bold uppercase tracking-[0.14em]">Rails</p>
              <p className="mt-4 text-lg font-extrabold leading-snug">
                ACH · Fedwire · SEPA · USDC · EURC · Base
              </p>
            </div>

            <div className="flex flex-col justify-between rounded-[28px] border border-[#E6EAE4] bg-[#FDFDFC] p-6 shadow-[0_18px_45px_rgba(22,51,0,0.08)]">
              <div className="flex items-center justify-between">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-[#163300] text-sm font-black text-[#9FE870]">
                  ✓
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

      {/* 6. Full-Bleed Deep-Forest Corridor Globe */}
      <CorridorGlobe />

      {/* 7. Horizontal Numbers Ticker */}
      <section
        aria-label="Platform metrics"
        className="fl-marquee-wrap overflow-hidden border-b border-[#E6EAE4] bg-[#FDFDFC] py-7"
      >
        <div className="fl-marquee-track-slow flex w-max items-center gap-8">
          {[...TICKER_METRICS, ...TICKER_METRICS].map((metric, idx) => (
            <div key={`${metric.label}-${idx}`} className="flex items-center gap-8">
              <div className="flex items-baseline gap-2.5 whitespace-nowrap text-2xl sm:text-3xl">
                <span className="font-extrabold tracking-tight text-[#163300] tabular-nums">
                  {metric.value}
                </span>
                <span className="font-normal text-[#45553B]">{metric.label}</span>
              </div>
              <span className="h-2 w-2 rounded-full bg-[#5B8A1E]" aria-hidden />
            </div>
          ))}
        </div>
      </section>

      {/* 8. Floating Badges Centerpiece + 3x2 Use-Case Grid */}
      <section id="use-cases" className="mx-auto max-w-6xl px-6 py-24">
        <div className="relative py-10 text-center lg:py-20">
          {/* Desktop decorative Lime-Voltage corner badges matching OpenDue's floating builder cloud */}
          <div
            aria-hidden
            className="pointer-events-none absolute left-4 top-0 hidden h-24 w-24 items-center justify-center rounded-3xl bg-[#12260A] text-xs font-bold text-[#9FE870] shadow-md lg:flex"
          >
            SEPA · ACH
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute right-6 top-2 hidden h-24 w-24 items-center justify-center rounded-3xl bg-[#F3F5F0] text-xs font-extrabold text-[#163300] lg:flex"
          >
            Base 0x
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute bottom-2 left-10 hidden h-24 w-24 items-center justify-center rounded-3xl bg-[#E9F5DF] text-xs font-bold text-[#163300] lg:flex"
          >
            Collect
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute bottom-0 right-10 hidden h-24 w-24 items-center justify-center rounded-3xl bg-[#9FE870] text-xs font-extrabold text-[#163300] lg:flex"
          >
            Convert
          </div>

          <h2 className="mx-auto max-w-xl text-3xl font-bold tracking-tight text-[#163300] sm:text-5xl">
            Built for global earners and freight treasuries
          </h2>
          <p className="mx-auto mt-4 max-w-md text-sm leading-relaxed text-[#45553B] sm:text-base">
            Logistics teams, remote contractors, suppliers, and cross-border companies run their
            money movement on F&amp;L.
          </p>
        </div>

        <div className="mt-12 grid grid-cols-1 border-l border-t border-[#E6EAE4] sm:grid-cols-2 lg:grid-cols-3">
          {USE_CASE_CARDS.map((card) => (
            <button
              key={card.title}
              type="button"
              onClick={() => goAuth('signup')}
              className="group flex flex-col justify-between border-b border-r border-[#E6EAE4] bg-[#FDFDFC] p-7 text-left transition-colors hover:bg-[#F3F5F0]/70"
            >
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="text-lg font-bold tracking-tight text-[#163300]">{card.title}</h3>
                  <span className="text-base font-bold text-[#163300] transition-transform group-hover:translate-x-1">
                    →
                  </span>
                </div>
                <p className="mt-2.5 text-sm leading-relaxed text-[#45553B]">{card.body}</p>
              </div>
              <p className="mt-6 text-xs font-semibold text-[#5B8A1E]">{card.tags}</p>
            </button>
          ))}
        </div>
      </section>

      {/* 9. Personal & Business Giant Rounded Cards */}
      <section className="mx-auto max-w-6xl px-6 pb-20">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="flex items-center gap-3 text-3xl font-bold tracking-tight text-[#163300] sm:text-4xl">
              <span className="h-3 w-3 shrink-0 rounded-full bg-[#163300]" aria-hidden />
              <span>One platform for personal and treasury flows</span>
            </h2>
            <p className="mt-2 text-sm text-[#45553B] sm:text-base">
              Pick the verification track that matches how you collect and disburse.
            </p>
          </div>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Personal dark card */}
          <div className="flex flex-col justify-between rounded-[36px] bg-[#163300] p-8 text-[#F4FAEB] sm:p-10">
            <div>
              <p className="text-2xl font-black uppercase tracking-tight text-[#9FE870]">
                {ACCOUNT_TIERS.individual.wordmark}
              </p>
              <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#F4FAEB]">
                {ACCOUNT_TIERS.individual.title}
              </h3>
              <p className="mt-2 text-sm text-[#C9E3AE]">{ACCOUNT_TIERS.individual.subtitle}</p>
              <ul className="mt-6 space-y-2.5 text-sm text-[#E9F5DF]">
                {ACCOUNT_TIERS.individual.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-2.5">
                    <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#9FE870] text-[10px] font-black text-[#163300]">
                      ✓
                    </span>
                    <span>{bullet}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-8 flex items-center justify-between border-t border-[#33461F] pt-6">
              <div>
                <p className="text-xs font-bold text-[#F4FAEB]">{ACCOUNT_TIERS.individual.badge}</p>
                <p className="text-xs text-[#A9BCA0]">{ACCOUNT_TIERS.individual.cta}</p>
              </div>
              <button
                type="button"
                onClick={() => goAuth('signup')}
                aria-label={ACCOUNT_TIERS.individual.cta}
                className="flex h-11 w-11 items-center justify-center rounded-full bg-[#9FE870] text-base font-bold text-[#163300] transition-transform hover:translate-x-0.5"
              >
                →
              </button>
            </div>
          </div>

          {/* Business spring card */}
          <div className="flex flex-col justify-between rounded-[36px] border border-[#E6EAE4] bg-[#E9F5DF] p-8 text-[#163300] sm:p-10">
            <div>
              <p className="text-2xl font-black uppercase tracking-tight text-[#5B8A1E]">
                {ACCOUNT_TIERS.business.wordmark}
              </p>
              <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#163300]">
                {ACCOUNT_TIERS.business.title}
              </h3>
              <p className="mt-2 text-sm text-[#45553B]">{ACCOUNT_TIERS.business.subtitle}</p>
              <ul className="mt-6 space-y-2.5 text-sm text-[#163300]">
                {ACCOUNT_TIERS.business.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-2.5">
                    <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[10px] font-black text-[#9FE870]">
                      ✓
                    </span>
                    <span>{bullet}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="mt-8 flex items-center justify-between border-t border-[#C4CCB4] pt-6">
              <div>
                <p className="text-xs font-bold text-[#163300]">{ACCOUNT_TIERS.business.badge}</p>
                <p className="text-xs text-[#45553B]">{ACCOUNT_TIERS.business.cta}</p>
              </div>
              <button
                type="button"
                onClick={() => goAuth('signup')}
                aria-label={ACCOUNT_TIERS.business.cta}
                className="flex h-11 w-11 items-center justify-center rounded-full bg-[#163300] text-base font-bold text-[#9FE870] transition-transform hover:translate-x-0.5"
              >
                →
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* 10. Security & Compliance Statement */}
      <section id="security" className="mx-auto max-w-6xl px-6 py-24 text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E9F5DF] text-[#163300]">
          <svg
            viewBox="0 0 24 24"
            className="h-7 w-7"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            aria-hidden
          >
            <rect x={4} y={11} width={16} height={10} rx={2.5} />
            <path d="M8 11V7a4 4 0 0 1 8 0v4" />
          </svg>
        </div>

        <h2 className="mx-auto mt-6 max-w-4xl text-[clamp(2.5rem,7vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-[#163300]">
          SECURITY
          <br />
          IS EVERYTHING
        </h2>

        <p className="mx-auto mt-5 max-w-lg text-sm leading-relaxed text-[#45553B] sm:text-base">
          Security and compliance are built in from day one — automated KYC/KYB screening, MPC Vault
          key isolation, row-level Supabase policies, and signed webhooks in one platform.
        </p>

        <div className="relative mx-auto mt-12 h-72 overflow-hidden rounded-[36px] border border-[#33461F] bg-[#12260A] sm:h-80">
          <img
            src={emeraldMoonrise}
            alt="Secure custodial infrastructure"
            className="h-full w-full object-cover opacity-50"
          />
          <div
            aria-hidden
            className="absolute inset-0 bg-gradient-to-t from-[#0E1F03]/95 via-[#12260A]/55 to-transparent"
          />

          <div className="absolute right-6 top-6 flex h-12 w-12 items-center justify-center rounded-full border border-[#33461F] bg-[#163300] text-[#9FE870]">
            <svg
              viewBox="0 0 24 24"
              className="h-6 w-6"
              fill="none"
              stroke="currentColor"
              strokeWidth={1.8}
              aria-hidden
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
          </div>

          <div className="absolute inset-x-6 bottom-6 flex flex-wrap justify-center gap-3">
            {['Sumsub KYC & KYB', 'Due MPC Vault · RLS Isolation', 'Signed Webhook Audits'].map(
              (badge) => (
                <span
                  key={badge}
                  className="rounded-full border border-[#33461F] bg-[#163300]/90 px-4 py-2 text-xs font-bold text-[#E9F5DF]"
                >
                  {badge}
                </span>
              ),
            )}
          </div>
        </div>
      </section>

      {/* 12. "Live in four steps" Interactive Horizontal Timeline */}
      <section className="mx-auto max-w-6xl px-6 pb-24">
        <div className="text-center">
          <h2 className="text-3xl font-bold tracking-tight text-[#163300] sm:text-5xl">
            Live in four steps
          </h2>
          <p className="mx-auto mt-3 max-w-md text-sm text-[#45553B] sm:text-base">
            What happens between creating your account and your first settled payment.
          </p>
        </div>

        {/* Floating step preview card */}
        <div className="mx-auto mt-12 flex max-w-md flex-col items-center">
          <div className="w-full rounded-3xl border border-[#33461F] bg-[#12260A] p-5 text-left text-[#F4FAEB] shadow-xl">
            <div className="flex items-center justify-between text-xs text-[#A9BCA0]">
              <div className="flex gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#33461F]" />
                <span className="h-2 w-2 rounded-full bg-[#33461F]" />
                <span className="h-2 w-2 rounded-full bg-[#9FE870]" />
              </div>
              <span className="font-mono">{activeLiveStep.badge}</span>
            </div>
            <p className="mt-4 font-mono text-sm font-bold text-[#9FE870]">
              {activeLiveStep.line1}
            </p>
          </div>

          <div className="-mt-4 flex items-center gap-3 rounded-full border border-[#E6EAE4] bg-[#FDFDFC] px-4 py-2.5 shadow-lg">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#163300] text-[10px] font-black text-[#9FE870]">
              ✓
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
            className="absolute left-0 right-0 top-2.5 hidden h-0.5 bg-[#E6EAE4] lg:block"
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
                      ? 'scale-110 border-[#5B8A1E] bg-[#9FE870]'
                      : completed
                        ? 'border-[#5B8A1E] bg-[#163300]'
                        : 'border-[#E6EAE4] bg-[#FDFDFC]'
                  }`}
                />
                <span className="mt-4 font-mono text-xs font-bold text-[#5B8A1E]">{step.step}</span>
                <h3
                  className={`mt-1 text-base font-bold tracking-tight ${
                    active ? 'text-[#163300]' : 'text-[#45553B]'
                  }`}
                >
                  {step.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-[#45553B] sm:text-sm">
                  {step.body}
                </p>
              </button>
            )
          })}
        </div>
      </section>

      {/* 13. Curved-Bottom Closing CTA + Multi-Column Dark Footer */}
      <div className="bg-[#12260A]">
        <section className="rounded-b-[48px] bg-[#FDFDFC] px-6 py-24 text-center sm:rounded-b-[64px] sm:py-28">
          <div className="mx-auto max-w-4xl">
            <h2 className="text-[clamp(2.5rem,7vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-[#163300]">
              MOVE MONEY
              <br />
              WITHOUT BORDERS
            </h2>
            <p className="mx-auto mt-5 max-w-md text-sm leading-relaxed text-[#45553B] sm:text-base">
              Open named USD &amp; EUR accounts in minutes, verify once, and settle globally on
              Base.
            </p>
            <div className="mt-8 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() => goAuth('signup')}
                className="inline-flex h-12 items-center rounded-full bg-[#163300] px-8 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5"
              >
                Open account
              </button>
              <button
                type="button"
                onClick={() => goAuth('login')}
                className="inline-flex h-12 items-center rounded-full border border-[#E6EAE4] bg-[#F3F5F0] px-8 text-xs font-bold uppercase tracking-[0.12em] text-[#163300] transition-colors hover:bg-[#E9F5DF]"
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
