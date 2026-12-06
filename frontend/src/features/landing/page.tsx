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
import { Icon } from '../../components/icons'
import { ICONS } from '../../components/iconPaths'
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
        className="mx-auto flex max-w-7xl flex-col items-center justify-center px-4 py-14 text-center sm:min-h-[calc(100svh-76px)] sm:px-6 sm:py-16"
      >
        <h1 className="mx-auto max-w-6xl text-[clamp(2.25rem,9vw,7.4rem)] font-black uppercase leading-[0.93] tracking-[-0.045em] text-[#163300]">
          GLOBAL PAYMENT
          <br />
          INFRASTRUCTURE.
          <br />
          <span className="text-[#5B8A1E]">ONE PLATFORM.</span>
        </h1>

        <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-[#45553B] sm:mt-8 sm:text-xl">
          Open named USD checking and European IBAN accounts for individuals or freight businesses.
          Collect locally on ACH, Wire, and SEPA — settle on Base or pay out worldwide.
        </p>

        <div className="mt-7 flex justify-center sm:mt-10">
          <button
            type="button"
            onClick={() => goAuth('signup')}
            className="inline-flex h-13 items-center gap-2 rounded-full bg-[#163300] px-9 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5"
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
              className="flex h-12 items-center gap-2.5 rounded-2xl bg-[#F3F5F0] px-5 text-sm font-bold tracking-tight text-[#45553B]"
            >
              {pill.flag ? (
                <img
                  src={pill.flag}
                  alt=""
                  aria-hidden
                  className="h-5 w-5 rounded-full object-cover ring-1 ring-[#E6EAE4]"
                />
              ) : (
                <Icon
                  d={ICONS[pill.icon ?? 'check']}
                  className="h-4 w-4 shrink-0 text-[#5B8A1E]"
                />
              )}
              <span>{pill.label}</span>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Interactive 4-Stage Product Menu (COLLECT / HOLD / CONVERT / PAY OUT) */}
      <ProductStage onCta={() => goAuth('signup')} />

      {/* 5. "Global payments that cost less to run" Section */}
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
              <p className="text-xs font-bold uppercase tracking-[0.14em] text-[#9FE870]">
                One API
              </p>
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

      {/* 6. Full-Bleed Deep-Forest Corridor Globe */}
      <CorridorGlobe />

      {/* 7. Horizontal Numbers Ticker */}
      <section
        aria-label="Platform metrics"
        className="fl-marquee-wrap overflow-hidden border-b border-[#E6EAE4] bg-[#FDFDFC] py-5 sm:py-7"
      >
        <div className="fl-marquee-track-slow flex w-max items-center gap-8">
          {[...TICKER_METRICS, ...TICKER_METRICS].map((metric, idx) => (
            <div key={`${metric.label}-${idx}`} className="flex items-center gap-8">
              <div className="flex items-baseline gap-2.5 whitespace-nowrap text-xl sm:text-3xl">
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
      <section id="use-cases" className="mx-auto max-w-6xl px-4 py-16 sm:px-6 sm:py-24">
        <div className="relative py-10 text-center lg:py-20">
          {/* Desktop decorative Lime-Voltage corner badges matching OpenDue's floating builder cloud */}
          <div
            aria-hidden
            className="pointer-events-none absolute left-4 top-0 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#12260A] text-xs font-bold text-[#9FE870] shadow-md lg:flex"
          >
            <Icon d={ICONS.bank} className="h-5 w-5" />
            <span>SEPA · ACH</span>
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute right-6 top-2 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#F3F5F0] text-xs font-extrabold text-[#163300] lg:flex"
          >
            <Icon d={ICONS.wallet} className="h-5 w-5 text-[#5B8A1E]" />
            <span>Base 0x</span>
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute bottom-2 left-10 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#E9F5DF] text-xs font-bold text-[#163300] lg:flex"
          >
            <Icon d={ICONS.inArrow} className="h-5 w-5 text-[#5B8A1E]" />
            <span>Collect</span>
          </div>
          <div
            aria-hidden
            className="pointer-events-none absolute bottom-0 right-10 hidden h-24 w-24 flex-col items-center justify-center gap-1.5 rounded-3xl bg-[#9FE870] text-xs font-extrabold text-[#163300] lg:flex"
          >
            <Icon d={ICONS.swapHorizontal} className="h-5 w-5" />
            <span>Convert</span>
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
              className="group flex flex-col justify-between border-b border-r border-[#E6EAE4] bg-[#FDFDFC] p-5 text-left transition-colors hover:bg-[#F3F5F0]/70 sm:p-7"
            >
              <div>
                <div className="mb-4 flex items-center justify-between">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E9F5DF] text-[#163300]">
                    <Icon d={ICONS[card.icon]} className="h-4 w-4" />
                  </span>
                  <Icon
                    d={ICONS.arrowRight}
                    className="h-4 w-4 text-[#163300] transition-transform group-hover:translate-x-1"
                  />
                </div>
                <h3 className="text-lg font-bold tracking-tight text-[#163300]">{card.title}</h3>
                <p className="mt-2.5 text-sm leading-relaxed text-[#45553B]">{card.body}</p>
              </div>
              <p className="mt-6 text-xs font-semibold text-[#5B8A1E]">{card.tags}</p>
            </button>
          ))}
        </div>
      </section>

      {/* 9. Personal & Business Giant Rounded Cards */}
      <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 sm:pb-20">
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
          <div className="flex flex-col justify-between rounded-[28px] bg-[#163300] p-6 text-[#F4FAEB] sm:rounded-[36px] sm:p-10">
            <div>
              <p className="inline-flex items-center gap-2 text-2xl font-black uppercase tracking-tight text-[#9FE870]">
                <Icon d={ICONS.user} className="h-5 w-5" />
                <span>{ACCOUNT_TIERS.individual.wordmark}</span>
              </p>
              <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#F4FAEB]">
                {ACCOUNT_TIERS.individual.title}
              </h3>
              <p className="mt-2 text-sm text-[#C9E3AE]">{ACCOUNT_TIERS.individual.subtitle}</p>
              <ul className="mt-6 space-y-2.5 text-sm text-[#E9F5DF]">
                {ACCOUNT_TIERS.individual.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-2.5">
                    <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#9FE870] text-[#163300]">
                      <Icon d={ICONS.check} className="h-2.5 w-2.5" />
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
                className="flex h-11 w-11 items-center justify-center rounded-full bg-[#9FE870] text-[#163300] transition-transform hover:translate-x-0.5"
              >
                <Icon d={ICONS.arrowRight} className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Business spring card */}
          <div className="flex flex-col justify-between rounded-[28px] border border-[#E6EAE4] bg-[#E9F5DF] p-6 text-[#163300] sm:rounded-[36px] sm:p-10">
            <div>
              <p className="inline-flex items-center gap-2 text-2xl font-black uppercase tracking-tight text-[#5B8A1E]">
                <Icon d={ICONS.building} className="h-5 w-5" />
                <span>{ACCOUNT_TIERS.business.wordmark}</span>
              </p>
              <h3 className="mt-6 text-2xl font-bold tracking-tight text-[#163300]">
                {ACCOUNT_TIERS.business.title}
              </h3>
              <p className="mt-2 text-sm text-[#45553B]">{ACCOUNT_TIERS.business.subtitle}</p>
              <ul className="mt-6 space-y-2.5 text-sm text-[#163300]">
                {ACCOUNT_TIERS.business.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-2.5">
                    <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#163300] text-[#9FE870]">
                      <Icon d={ICONS.check} className="h-2.5 w-2.5" />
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
                className="flex h-11 w-11 items-center justify-center rounded-full bg-[#163300] text-[#9FE870] transition-transform hover:translate-x-0.5"
              >
                <Icon d={ICONS.arrowRight} className="h-4 w-4" />
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* 10. Security & Compliance Statement */}
      <section id="security" className="mx-auto max-w-6xl px-4 py-16 text-center sm:px-6 sm:py-24">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E9F5DF] text-[#163300]">
          <Icon d={ICONS.lock} className="h-7 w-7" />
        </div>

        <h2 className="mx-auto mt-6 max-w-4xl text-[clamp(2.1rem,7.5vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-[#163300]">
          SECURITY
          <br />
          IS EVERYTHING
        </h2>

        <p className="mx-auto mt-5 max-w-lg text-sm leading-relaxed text-[#45553B] sm:text-base">
          Security and compliance are built in from day one — automated KYC/KYB screening, MPC Vault
          key isolation, row-level Supabase policies, and signed webhooks in one platform.
        </p>

        <div className="relative mx-auto mt-10 flex min-h-[20rem] flex-col justify-end overflow-hidden rounded-[28px] border border-[#33461F] bg-[#12260A] p-5 sm:mt-12 sm:h-80 sm:rounded-[36px] sm:p-6">
          <img
            src={emeraldMoonrise}
            alt="Secure custodial infrastructure"
            className="absolute inset-0 h-full w-full object-cover opacity-50"
          />
          <div
            aria-hidden
            className="absolute inset-0 bg-gradient-to-t from-[#0E1F03]/95 via-[#12260A]/55 to-transparent"
          />

          <div className="absolute right-5 top-5 z-10 flex h-11 w-11 items-center justify-center rounded-full border border-[#33461F] bg-[#163300] text-[#9FE870] sm:right-6 sm:top-6 sm:h-12 sm:w-12">
            <Icon d={ICONS.shieldCheck} className="h-5 w-5 sm:h-6 sm:w-6" />
          </div>

          <div className="relative z-10 mt-auto flex flex-wrap justify-center gap-2.5 pt-20 sm:gap-3">
            {[
              { label: 'Sumsub KYC & KYB', icon: ICONS.userCheck },
              { label: 'Due MPC Vault · RLS Isolation', icon: ICONS.lock },
              { label: 'Signed Webhook Audits', icon: ICONS.shieldCheck },
            ].map((badge) => (
              <span
                key={badge.label}
                className="inline-flex items-center gap-2 rounded-full border border-[#33461F] bg-[#163300]/90 px-3.5 py-2 text-xs font-bold text-[#E9F5DF] sm:px-4"
              >
                <Icon d={badge.icon} className="h-3.5 w-3.5 text-[#9FE870]" />
                <span>{badge.label}</span>
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* 12. "Live in four steps" Interactive Horizontal Timeline */}
      <section className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 sm:pb-24">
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
                >
                  {completed && !active && <Icon d={ICONS.check} className="h-3 w-3 text-[#9FE870]" />}
                </span>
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
        <section className="rounded-b-[32px] bg-[#FDFDFC] px-4 py-16 text-center sm:rounded-b-[64px] sm:px-6 sm:py-28">
          <div className="mx-auto max-w-4xl">
            <h2 className="text-[clamp(2.1rem,7.5vw,5.5rem)] font-black uppercase leading-[0.94] tracking-[-0.045em] text-[#163300]">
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
                className="inline-flex h-12 items-center gap-2 rounded-full bg-[#163300] px-8 text-xs font-bold uppercase tracking-[0.12em] text-[#9FE870] transition-transform hover:-translate-y-0.5"
              >
                <span>Open account</span>
                <Icon d={ICONS.arrowRight} className="h-3.5 w-3.5" />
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
