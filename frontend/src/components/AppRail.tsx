/*
  AppRail — sticky OpenDue-style pill header navigation + mobile bottom bar
  shared by signed-in pages (/app, /kyc).
*/

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { clearUserCache } from '../services/cache'
import { fetchProfile, getCachedRailProfile, setCachedRailProfile } from '../services/profiles'
import { supabase } from '../services/supabase'
import type { UserProfile } from '../types/user'
import { ICONS } from './iconPaths'
import { Icon } from './icons'
import { Logo } from './Logo'

export function AppRail({ active }: { active: 'home' | 'kyc' | 'history' | 'accounts' }) {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<UserProfile | null>(getCachedRailProfile)
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return (localStorage.getItem('fl-theme') as 'light' | 'dark') ?? 'light'
    } catch {
      return 'light'
    }
  })

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('fl-theme', theme)
    } catch {
      // Ignore storage access restrictions
    }
  }, [theme])

  useEffect(() => {
    void supabase.auth
      .getUser()
      .then(({ data: { user } }) => {
        if (!user) {
          setCachedRailProfile(null)
          setProfile(null)
          return null
        }
        return fetchProfile(user.id).then((p) => {
          setCachedRailProfile(p)
          setProfile(p)
        })
      })
      .catch(() => null)
  }, [])

  const kyc = profile?.kyc_status ?? null
  const verified = kyc === 'approved' && profile?.tos_status === 'accepted'
  const toId = (id: string) => navigate(`/app#${id}`)
  const toggleTheme = () => setTheme(theme === 'light' ? 'dark' : 'light')

  const navItems = [
    { id: 'home' as const, label: 'Overview', icon: ICONS.home, onClick: () => navigate('/app') },
    {
      id: 'history' as const,
      label: 'Activity',
      icon: ICONS.list,
      onClick: () => navigate('/activity'),
    },
    {
      id: 'accounts' as const,
      label: 'Accounts',
      icon: ICONS.doc,
      onClick: () => toId('accounts'),
    },
    {
      id: 'kyc' as const,
      label: verified ? 'Setup' : 'Verify',
      icon: verified ? ICONS.shieldCheck : ICONS.userCheck,
      dot: !verified && kyc !== null,
      onClick: () => navigate('/kyc'),
    },
  ]

  return (
    <>
      {/* Desktop & Mobile Top Pill Header */}
      <header className="sticky top-0 z-30 border-b border-line/70 bg-paper/90 backdrop-blur-md">
        <div className="relative mx-auto flex max-w-7xl items-center justify-between px-5 py-3.5 md:px-8">
          <button type="button" onClick={() => navigate('/app')} aria-label="F&L dashboard">
            <Logo />
          </button>

          {/* Center Dark Pill Navigation (Desktop) */}
          <nav
            aria-label="App navigation"
            className="hidden items-center gap-1 rounded-full bg-[#163300] p-1 md:flex"
          >
            {navItems.map((item) => {
              const isActive = active === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={item.onClick}
                  className={`relative inline-flex items-center gap-2 rounded-full px-4 py-2 text-[11px] font-bold uppercase tracking-[0.08em] transition-colors ${
                    isActive ? 'bg-[#9FE870] text-[#163300]' : 'text-[#E9F5DF] hover:text-[#9FE870]'
                  }`}
                >
                  <span>{item.label}</span>
                  {item.dot && !isActive && (
                    <span
                      className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#9FE870]"
                      aria-hidden
                    />
                  )}
                </button>
              )
            })}
          </nav>

          {/* Right Controls */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
              title={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
              className="flex h-10 w-10 items-center justify-center rounded-full border border-line bg-fog text-muted transition-colors hover:bg-spring hover:text-ink"
            >
              <ThemeIcon theme={theme} />
            </button>
            <button
              type="button"
              onClick={() => {
                setCachedRailProfile(null)
                clearUserCache()
                void supabase.auth.signOut()
              }}
              className="inline-flex h-10 items-center gap-2 rounded-full border border-line bg-fog px-4 text-[11px] font-bold uppercase tracking-[0.08em] text-ink transition-colors hover:bg-spring"
            >
              <Icon d={ICONS.signOut} className="h-4 w-4" />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Bottom Pill Bar */}
      <nav
        aria-label="Mobile navigation"
        className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-line bg-paper/95 px-2 py-2 backdrop-blur-md md:hidden"
      >
        {navItems.map((item) => {
          const isActive = active === item.id
          return (
            <button
              key={item.id}
              type="button"
              onClick={item.onClick}
              aria-label={item.label}
              className={`flex flex-col items-center gap-1 rounded-2xl px-3.5 py-1.5 text-[10px] font-bold uppercase tracking-wider transition-colors ${
                isActive ? 'bg-[#163300] text-[#9FE870]' : 'text-muted hover:text-ink'
              }`}
            >
              <Icon d={item.icon} className="h-4 w-4" />
              <span>{item.label}</span>
            </button>
          )
        })}
      </nav>
    </>
  )
}

function ThemeIcon({ theme }: { theme: 'light' | 'dark' }) {
  return theme === 'light' ? (
    <svg
      viewBox="0 0 24 24"
      className="h-4 w-4"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M20.5 14.6A8.2 8.2 0 0 1 9.4 3.5a8.2 8.2 0 1 0 11.1 11.1Z" />
    </svg>
  ) : (
    <svg
      viewBox="0 0 24 24"
      className="h-4 w-4"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <circle cx={12} cy={12} r={4} />
      <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5 5l1.4 1.4M17.6 17.6 19 19M19 5l-1.4 1.4M6.4 17.6 5 19" />
    </svg>
  )
}
