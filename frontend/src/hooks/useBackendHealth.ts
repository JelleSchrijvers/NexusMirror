import { useEffect, useState } from 'react'
import { fetchHealth } from '../services/health.ts'

export type BackendHealth = 'checking' | 'online' | 'offline'

export const POLL_INTERVAL_MS = 5000

export function useBackendHealth(): BackendHealth {
  const [health, setHealth] = useState<BackendHealth>('checking')

  useEffect(() => {
    // Guards against state updates after unmount (StrictMode mounts twice in dev).
    let active = true
    let timerId: ReturnType<typeof setTimeout> | undefined
    let controller: AbortController | undefined

    // Each check schedules the next one only after it finishes, so checks never overlap.
    async function check() {
      controller = new AbortController()
      let next: BackendHealth
      try {
        await fetchHealth({ signal: controller.signal })
        next = 'online'
      } catch {
        next = 'offline'
      }
      if (!active) {
        return
      }
      setHealth(next)
      timerId = setTimeout(check, POLL_INTERVAL_MS)
    }

    void check()

    return () => {
      active = false
      clearTimeout(timerId)
      controller?.abort()
    }
  }, [])

  return health
}
