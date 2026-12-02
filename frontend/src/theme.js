import { useCallback, useEffect, useState } from 'react'

const prefersDark = () => window.matchMedia?.('(prefers-color-scheme: dark)').matches

/** Light/dark theme, remembered per device; follows the OS until the user picks one. */
export function useTheme() {
  const [theme, setTheme] = useState(() => (document.documentElement.classList.contains('dark') ? 'dark' : 'light'))

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])

  useEffect(() => {
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)')
    const onChange = () => !localStorage.getItem('theme') && setTheme(prefersDark() ? 'dark' : 'light')
    mq?.addEventListener('change', onChange)
    return () => mq?.removeEventListener('change', onChange)
  }, [])

  const toggle = useCallback(() => {
    setTheme((t) => {
      const next = t === 'dark' ? 'light' : 'dark'
      localStorage.setItem('theme', next)
      return next
    })
  }, [])

  return { theme, toggle }
}
