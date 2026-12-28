/*
  AppRail — sticky OpenDue-style pill header navigation + mobile bottom bar
  shared by signed-in pages (/app, /activity, /kyc).
*/

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTheme } from '../../hooks/useTheme'
import { getAuthSession, signOut, subscribeAuth } from '../../services/auth'
import { fetchProfile, getCachedRailProfile, setCachedRailProfile } from '../../services/profiles'
import type { UserProfile } from '../../types/user'
import { Icon, ICONS } from '../icons'
import { Logo } from '../Logo'

export function AppRail({ active }: { active: 'home' | 'history' | 'accounts' | 'kyc' }) {
  const navigate = useNavigate()
  const [profile, setProfile] = useState<UserProfile | null>(
    () => getCachedRailProfile() ?? getAuthSession()?.user ?? null,
  )
  const { theme, toggleTheme } = useTheme()

  useEffect(() => {
    let cancelled = false

    const loadProfile = () => {
      const session = getAuthSession()
      if (!session) {
        setCachedRailProfile(null)
        setProfile(null)
        return
      }
      fetchProfile()
        .then((p) => {
          if (!cancelled) {
            setCachedRailProfile(p)
            setProfile(p)
          }
        })
        .catch(() => null)
    }

    loadProfile()

    const unsubscribe = subscribeAuth((session) => {
      if (cancelled) return
      if (!session) {
        setCachedRailProfile(null)
        setProfile(null)
      } else {
        setProfile(session.user)
      }
    })

    return () => {
      cancelled = true
      unsubscribe()
    }
  }, [])

  const kyc = profile?.kyc_status ?? null
  const verified = kyc === 'approved' && profile?.tos_status === 'accepted'
  const toId = (id: string) => navigate(`/app#${id}`)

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
                  aria-current={isActive ? 'page' : undefined}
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
              <Icon
                d={theme === 'light' ? ICONS.themeMoon : ICONS.themeSun}
                strokeWidth={1.8}
                className="h-4 w-4"
              />
            </button>
            <button
              type="button"
              aria-label="Sign out"
              onClick={() => {
                setCachedRailProfile(null)
                void signOut()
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
              aria-current={isActive ? 'page' : undefined}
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
