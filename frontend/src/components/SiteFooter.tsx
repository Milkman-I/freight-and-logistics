/* ============================================================
   F&L components — SiteFooter
   Deep-forest multi-column footer shared by the landing and legal
   pages. `anchorPrefix="/"` makes section links return home.
   ============================================================ */

import { Link } from 'react-router-dom'
import { Logo } from './Logo'

const COLUMNS = [
  {
    label: 'Platform',
    links: [
      { label: 'Virtual accounts', to: '#products' },
      { label: 'US & EU rails', to: '#rails' },
      { label: 'Security', to: '#security' },
    ],
  },
  {
    label: 'Use Cases',
    links: [
      { label: 'Freight & Logistics', to: '#use-cases' },
      { label: 'Global Freelancers', to: '#use-cases' },
      { label: 'Treasury Operations', to: '#use-cases' },
    ],
  },
] as const

export function SiteFooter({ anchorPrefix = '' }: { anchorPrefix?: string }) {
  return (
    <footer className="bg-[#12260A] text-[#E9F5DF]">
      <div className="mx-auto max-w-6xl px-6 pb-12 pt-16 sm:pt-20">
        <div className="grid grid-cols-1 gap-10 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <Logo variant="light" />
            <div className="mt-6 flex gap-2.5">
              <a
                href="mailto:mohamed@freightandlogistics.online"
                aria-label="Email support"
                className="flex h-9 w-9 items-center justify-center rounded-full border border-[#33461F] text-[#C9E3AE] transition-colors hover:border-[#9FE870] hover:text-[#9FE870]"
              >
                <svg
                  viewBox="0 0 24 24"
                  className="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  aria-hidden
                >
                  <rect x={3} y={5} width={18} height={14} rx={2} />
                  <path d="m3 7 9 6 9-6" />
                </svg>
              </a>
              <a
                href="tel:+12017371175"
                aria-label="Call support"
                className="flex h-9 w-9 items-center justify-center rounded-full border border-[#33461F] text-[#C9E3AE] transition-colors hover:border-[#9FE870] hover:text-[#9FE870]"
              >
                <svg
                  viewBox="0 0 24 24"
                  className="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.8}
                  aria-hidden
                >
                  <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6A19.79 19.79 0 0 1 2.12 4.18 2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.12.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.58 2.81.7A2 2 0 0 1 22 16.92Z" />
                </svg>
              </a>
            </div>
          </div>

          {COLUMNS.map((col) => (
            <div key={col.label}>
              <p className="text-xs font-semibold text-[#A9BCA0]">{col.label}</p>
              <ul className="mt-4 space-y-2.5 text-sm">
                {col.links.map((link) => (
                  <li key={link.label}>
                    <a
                      href={`${anchorPrefix}${link.to}`}
                      className="transition-colors hover:text-[#9FE870]"
                    >
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}

          <div>
            <p className="text-xs font-semibold text-[#A9BCA0]">Headquarters</p>
            <p className="mt-4 text-sm leading-relaxed text-[#E9F5DF]">
              25 Roseland Ave, 2FL
              <br />
              Caldwell, NJ 07006
              <br />
              <span className="text-xs text-[#A9BCA0]">24 / 7 Support</span>
            </p>
          </div>

          <div>
            <p className="text-xs font-semibold text-[#A9BCA0]">Legal</p>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li>
                <Link to="/terms" className="transition-colors hover:text-[#9FE870]">
                  Terms of Service
                </Link>
              </li>
              <li>
                <Link to="/privacy" className="transition-colors hover:text-[#9FE870]">
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link to="/login" className="transition-colors hover:text-[#9FE870]">
                  Sign in
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <hr className="my-10 border-[#33461F]" />

        <div className="space-y-3 text-xs leading-relaxed text-[#A9BCA0]">
          <p>© 2026 Freight And Logistics LLC. All rights reserved.</p>
          <p>
            Freight And Logistics LLC operates global payment collection, FX quoting, and stablecoin
            settlement infrastructure integrated with licensed custodial and banking partners.
            Individual KYC and corporate KYB verification are required prior to opening US Checking
            and Named EUR SEPA IBAN accounts.
          </p>
        </div>
      </div>
    </footer>
  )
}
