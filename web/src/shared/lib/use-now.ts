import { useEffect, useState } from 'react'

const TICK_MS = 1000

/** The browser's time in milliseconds, updated every second. */
export function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), TICK_MS)
    return () => window.clearInterval(id)
  }, [])
  return now
}
