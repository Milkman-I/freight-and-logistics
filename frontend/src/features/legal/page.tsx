/*
  features/legal — /terms and /privacy.
  OpenDue-inspired editorial legal layout using shared SiteHeader & SiteFooter.
*/

import { Link } from 'react-router-dom'
import { SiteFooter } from '../../components/layout/SiteFooter'
import { SiteHeader } from '../../components/layout/SiteHeader'
import { PRIVACY, TERMS } from '../../constants/legal'

export function LegalPage({ kind }: { kind: 'terms' | 'privacy' }) {
  const doc = kind === 'terms' ? TERMS : PRIVACY

  return (
    <main className="min-h-screen bg-[#FDFDFC] text-[#163300]">
      <SiteHeader anchorPrefix="/" />

      <div className="bg-[#12260A]">
        <div className="rounded-b-[48px] bg-[#FDFDFC] pb-24 pt-12 sm:rounded-b-[64px] sm:pt-16">
          <div className="mx-auto max-w-6xl px-6">
            {/* Editorial Header + Doc Switcher */}
            <div className="flex flex-col gap-6 border-b border-[#E6EAE4] pb-10 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <span className="inline-flex rounded-full bg-[#E9F5DF] px-3 py-1 text-[11px] font-bold uppercase tracking-[0.14em] text-[#5B8A1E]">
                  Legal · Freight And Logistics LLC
                </span>
                <h1 className="mt-4 text-4xl font-black uppercase tracking-[-0.04em] text-[#163300] sm:text-5xl">
                  {doc.title}
                </h1>
                <p className="mt-2 text-sm text-[#45553B]">Last updated: {doc.updated}</p>
              </div>

              <div className="inline-flex w-fit items-center rounded-full bg-[#163300] p-1">
                <Link
                  to="/terms"
                  className={`rounded-full px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors ${
                    kind === 'terms'
                      ? 'bg-[#9FE870] text-[#163300]'
                      : 'text-[#E9F5DF] hover:text-[#9FE870]'
                  }`}
                >
                  Terms
                </Link>
                <Link
                  to="/privacy"
                  className={`rounded-full px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors ${
                    kind === 'privacy'
                      ? 'bg-[#9FE870] text-[#163300]'
                      : 'text-[#E9F5DF] hover:text-[#9FE870]'
                  }`}
                >
                  Privacy
                </Link>
              </div>
            </div>

            {/* 2-Column TOC + Sections */}
            <div className="mt-10 grid grid-cols-1 gap-10 lg:grid-cols-[260px_1fr]">
              <aside className="hidden lg:block">
                <div className="sticky top-24 rounded-[28px] border border-[#E6EAE4] bg-[#F3F5F0] p-5">
                  <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-[#5B8A1E]">
                    On this page
                  </p>
                  <nav className="mt-3 space-y-1 text-xs">
                    {doc.sections.map((section, idx) => (
                      <a
                        key={section.title}
                        href={`#sec-${idx + 1}`}
                        className="block rounded-xl px-3 py-2 font-semibold text-[#45553B] transition-colors hover:bg-[#FDFDFC] hover:text-[#163300]"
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
                    className="scroll-mt-24 rounded-[28px] border border-[#E6EAE4] bg-[#F3F5F0]/60 p-7"
                  >
                    <h2 className="flex items-center gap-2.5 text-lg font-bold tracking-tight text-[#163300]">
                      <span
                        className="h-2.5 w-2.5 shrink-0 rounded-full bg-[#163300]"
                        aria-hidden
                      />
                      {section.title}
                    </h2>
                    {section.body.map((para, i) => (
                      <p key={i} className="mt-3 text-[15px] leading-relaxed text-[#45553B]">
                        {para}
                      </p>
                    ))}
                  </section>
                ))}

                <p className="rounded-[24px] border border-[#E6EAE4] bg-[#E9F5DF]/60 p-5 text-xs leading-relaxed text-[#45553B]">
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
