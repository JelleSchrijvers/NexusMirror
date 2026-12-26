import type { ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { fetchHealth } from '../services/health.ts'
import type { BackendHealth } from './backendHealthContext.ts'
import { BackendHealthContext, POLL_INTERVAL_MS } from './backendHealthContext.ts'

// The only poll loop: consumers read its result through useBackendHealth().
export function BackendHealthProvider({ children }: { children: ReactNode }) {
  const [health, setHealth] = useState<BackendHealth>({
    state: 'checking',
    version: null,
    lastChecked: null,
  })

  useEffect(() => {
    // Guards against state updates after unmount (StrictMode mounts twice in dev).
    let active = true
    let timerId: ReturnType<typeof setTimeout> | undefined
    let controller: AbortController | undefined

    // Each check schedules the next one only after it finishes, so checks never overlap.
    async function check() {
      controller = new AbortController()
      let result: Pick<BackendHealth, 'state' | 'version'>
      try {
        const { version } = await fetchHealth({ signal: controller.signal })
        result = { state: 'online', version }
      } catch {
        result = { state: 'offline', version: null }
      }
      if (!active) {
        return
      }
      setHealth({ ...result, lastChecked: new Date() })
      timerId = setTimeout(check, POLL_INTERVAL_MS)
    }

    void check()

    return () => {
      active = false
      clearTimeout(timerId)
      controller?.abort()
    }
  }, [])

  return <BackendHealthContext value={health}>{children}</BackendHealthContext>
}
