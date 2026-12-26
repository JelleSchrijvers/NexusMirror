import { createContext, useContext } from 'react'

export const POLL_INTERVAL_MS = 5000

export type BackendHealthState = 'checking' | 'online' | 'offline'

export interface BackendHealth {
  state: BackendHealthState
  // Only known while online.
  version: string | null
  // When the last check finished, successful or not.
  lastChecked: Date | null
}

export const BackendHealthContext = createContext<BackendHealth | null>(null)

export function useBackendHealth(): BackendHealth {
  const value = useContext(BackendHealthContext)
  if (value === null) {
    throw new Error('useBackendHealth must be used inside <BackendHealthProvider>')
  }
  return value
}
