import { useEffect, useState } from 'react'
import { msUntilNextSecond } from '../utils/time.ts'

// Re-renders once per second, aligned to the start of each second.
// A self-rescheduling setTimeout is used instead of setInterval because
// intervals drift: each tick fires a little late, and the error accumulates.
export function useNow(): Date {
  const [now, setNow] = useState<Date>(() => new Date())

  useEffect(() => {
    let timeoutId: number

    const scheduleNextTick = () => {
      timeoutId = window.setTimeout(() => {
        setNow(new Date())
        scheduleNextTick()
      }, msUntilNextSecond(new Date()))
    }

    scheduleNextTick()

    // Clears the single pending timeout. Safe under StrictMode, which
    // mounts, unmounts and remounts the effect in development.
    return () => window.clearTimeout(timeoutId)
  }, [])

  return now
}
