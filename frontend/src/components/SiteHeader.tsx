/* ============================================================
   F&L components — SiteHeader
   Public sticky pill navbar shared by the landing and legal pages.
   `anchorPrefix="/"` makes section links jump back to the home page.
   ============================================================ */

import { Link, useNavigate } from 'react-router-dom'
import { NAV_LINKS } from '../constants/site'
import { Logo } from './Logo'

export function SiteHeader({ anchorPrefix = '' }: { anchorPrefix?: string }) {
  const navigate = useNavigate()

  return (
    <header className="sticky top-0 z-40 bg-[#FDFDFC]/90 backdrop-blur-md">
      <div className="relative mx-auto flex max-w-7xl items-center justify-between px-4 py-4 sm:px-6">
        <nav
          aria-label="Primary navigation"
          className="hidden items-center gap-6 rounded-full bg-[#163300] px-6 py-3 lg:flex"
        >
          {NAV_LINKS.map((link) => (
            <a
              key={link.label}
              href={`${anchorPrefix}${link.to}`}
              className="text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:text-[#9FE870]"
            >
              {link.label}
            </a>
          ))}
        </nav>

        {anchorPrefix ? (
          <Link
            to="/"
            aria-label="F&L home"
            className="lg:absolute lg:left-1/2 lg:-translate-x-1/2"
          >
            <Logo variant="dark" />
          </Link>
        ) : (
          <a
            href="#top"
            aria-label="F&L home"
            className="lg:absolute lg:left-1/2 lg:-translate-x-1/2"
          >
            <Logo variant="dark" />
          </a>
        )}

        <div className="flex items-center rounded-full bg-[#163300] p-1">
          <button
            type="button"
            onClick={() => navigate('/login')}
            className="px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:text-[#9FE870]"
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => navigate('/signup')}
            className="rounded-full bg-[#9FE870] px-4 py-2 text-[11px] font-extrabold uppercase tracking-[0.08em] text-[#163300] transition-opacity hover:opacity-95"
          >
            Open account
          </button>
        </div>
      </div>
    </header>
  )
}
