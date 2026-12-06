/* ============================================================
   F&L components — SiteHeader
   Public sticky pill navbar shared by the landing and legal pages.
   `anchorPrefix="/"` makes section links jump back to the home page.
   ============================================================ */

import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { NAV_LINKS } from '../constants/site'
import { Icon } from './icons'
import { ICONS } from './iconPaths'
import { Logo } from './Logo'

export function SiteHeader({ anchorPrefix = '' }: { anchorPrefix?: string }) {
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)

  return (
    <header className="sticky top-0 z-40 bg-[#FDFDFC]/90 backdrop-blur-md">
      <div className="relative mx-auto flex max-w-7xl items-center justify-between gap-2 px-3 py-3 sm:px-6 sm:py-4">
        <div className="flex items-center gap-2 lg:hidden">
          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={menuOpen}
            className="flex h-9 w-9 items-center justify-center rounded-full border border-[#E6EAE4] bg-[#F3F5F0] text-[#163300]"
          >
            <Icon d={menuOpen ? ICONS.close : ICONS.menu} className="h-4 w-4" />
          </button>
          {anchorPrefix ? (
            <Link to="/" aria-label="F&L home">
              <Logo variant="dark" />
            </Link>
          ) : (
            <a href="#top" aria-label="F&L home">
              <Logo variant="dark" />
            </a>
          )}
        </div>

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
            className="hidden lg:absolute lg:left-1/2 lg:block lg:-translate-x-1/2"
          >
            <Logo variant="dark" />
          </Link>
        ) : (
          <a
            href="#top"
            aria-label="F&L home"
            className="hidden lg:absolute lg:left-1/2 lg:block lg:-translate-x-1/2"
          >
            <Logo variant="dark" />
          </a>
        )}

        <div className="flex shrink-0 items-center rounded-full bg-[#163300] p-1">
          <button
            type="button"
            onClick={() => navigate('/login')}
            className="whitespace-nowrap px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-[0.08em] text-[#E9F5DF] transition-colors hover:text-[#9FE870] sm:px-4 sm:py-2 sm:text-[11px]"
          >
            Sign in
          </button>
          <button
            type="button"
            onClick={() => navigate('/signup')}
            className="whitespace-nowrap rounded-full bg-[#9FE870] px-2.5 py-1.5 text-[10px] font-extrabold uppercase tracking-[0.08em] text-[#163300] transition-opacity hover:opacity-95 sm:px-4 sm:py-2 sm:text-[11px]"
          >
            Open account
          </button>
        </div>
      </div>

      {menuOpen && (
        <nav
          aria-label="Mobile navigation"
          className="border-t border-[#E6EAE4] bg-[#FDFDFC] px-4 py-3 lg:hidden"
        >
          <div className="flex flex-col gap-1">
            {NAV_LINKS.map((link) => (
              <a
                key={link.label}
                href={`${anchorPrefix}${link.to}`}
                onClick={() => setMenuOpen(false)}
                className="rounded-xl px-3 py-2.5 text-xs font-bold uppercase tracking-[0.08em] text-[#163300] transition-colors hover:bg-[#F3F5F0]"
              >
                {link.label}
              </a>
            ))}
          </div>
        </nav>
      )}
    </header>
  )
}
