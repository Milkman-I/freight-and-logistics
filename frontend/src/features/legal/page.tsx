/*
  features/legal — /terms and /privacy.
  OpenDue-inspired editorial legal layout using shared SiteHeader & SiteFooter.
*/

import { Link } from 'react-router-dom'
import { SiteFooter } from '../../components/layout/SiteFooter'
import { SiteHeader } from '../../components/layout/SiteHeader'
import { SlidingPill } from '../../components/ui'
import { PRIVACY, TERMS } from '../../constants/legal'

export function LegalPage({ kind }: { kind: 'terms' | 'privacy' }) {
  const doc = kind === 'terms' ? TERMS : PRIVACY

  return (
    <main className="min-h-screen bg-paper text-ink">
      <SiteHeader anchorPrefix="/" />

      <div className="bg-[#12260A]">
        <div className="rounded-b-[32px] bg-paper pb-24 pt-12 sm:rounded-b-[56px] sm:pt-16">
          <div className="mx-auto max-w-6xl px-6">
            {/* Editorial Header + Doc Switcher */}
            <div className="flex flex-col gap-6 border-b border-line pb-10 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <span className="inline-flex rounded-full bg-spring px-3 py-1 text-[11px] font-bold uppercase tracking-[0.14em] text-moss dark:text-lime">
                  Legal · Freight And Logistics LLC
                </span>
                <h1 className="mt-4 text-4xl font-black uppercase tracking-[-0.04em] text-ink sm:text-5xl">
                  {doc.title}
                </h1>
                <p className="mt-2 text-sm text-muted">Last updated: {doc.updated}</p>
              </div>

              <SlidingPill
                persistKey="legal-tabs"
                activeId={kind}
                items={[
                  { id: 'terms', label: 'Terms' },
                  { id: 'privacy', label: 'Privacy' },
                ]}
                renderItem={(item, isActive) => (
                  <Link
                    to={item.id === 'terms' ? '/terms' : '/privacy'}
                    className={`block rounded-full px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors duration-200 ${
                      isActive ? 'text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
                    }`}
                  >
                    {item.label}
                  </Link>
                )}
              />
            </div>

            {/* 2-Column TOC + Sections */}
            <div className="mt-10 grid grid-cols-1 gap-10 lg:grid-cols-[260px_1fr]">
              <aside className="hidden lg:block">
                <div className="sticky top-24 rounded-2xl border border-line bg-fog p-5">
                  <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-moss dark:text-lime">
                    On this page
                  </p>
                  <nav className="mt-3 space-y-1 text-xs">
                    {doc.sections.map((section, idx) => (
                      <a
                        key={section.title}
                        href={`#sec-${idx + 1}`}
                        className="block rounded-xl px-3 py-2 font-semibold text-muted transition-colors hover:bg-paper hover:text-ink"
                      >
                        {section.title}
                      </a>
                    ))}
                  </nav>
                </div>
              </aside>

              <article className="min-w-0 max-w-3xl space-y-6">
                {doc.sections.map((section, idx) => (
                  <section
                    key={section.title}
                    id={`sec-${idx + 1}`}
                    className="scroll-mt-24 rounded-2xl border border-line bg-fog/60 p-7"
                  >
                    <h2 className="text-lg font-bold tracking-tight text-ink">{section.title}</h2>
                    {section.body.map((para, i) => (
                      <p key={i} className="mt-3 text-[15px] leading-relaxed text-muted">
                        {para}
                      </p>
                    ))}
                  </section>
                ))}

                <p className="rounded-2xl border border-line bg-spring/60 p-5 text-xs leading-relaxed text-muted">
                  This document is provided as a functional starting point and is not legal advice.
                  Have it reviewed by qualified counsel in your jurisdiction before publishing it as
                  your binding agreement.
                </p>
              </article>
            </div>
          </div>
        </div>

        <SiteFooter anchorPrefix="/" />
      </div>
    </main>
  )
}
