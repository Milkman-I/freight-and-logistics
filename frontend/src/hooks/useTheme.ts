import { useCallback, useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

function readStoredTheme(): Theme {
  try {
    const raw = localStorage.getItem('fl-theme')
    return raw === 'dark' || raw === 'light' ? raw : 'light'
  } catch {
    return 'light'
  }
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(readStoredTheme)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('fl-theme', theme)
    } catch {
      // Ignore storage access restrictions
    }
  }, [theme])

  const toggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'light' ? 'dark' : 'light'))
  }, [])

  return { theme, setTheme, toggleTheme }
}
