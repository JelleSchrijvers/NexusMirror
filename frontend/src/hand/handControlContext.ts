import { createContext, useContext } from 'react'
import type {
  HandClickMessage,
  HandPointerMessage,
  TrackingStatus,
} from '../types/tracking.ts'

export type HandConnection = 'off' | 'connecting' | 'connected' | 'lost'

export type HandEvent = HandPointerMessage | HandClickMessage

export type HandListener = (event: HandEvent) => void

export interface HandControlState {
  connection: HandConnection
  tracking: TrackingStatus
}

export interface HandControlValue extends HandControlState {
  // Pointer events come 15 times a second, so they bypass React state: update
  // the DOM directly from the listener. Returns the unsubscribe function.
  subscribe: (listener: HandListener) => () => void
}

export const TRACKING_OFF: TrackingStatus = { state: 'off', error: null, camera: null }

export const HandControlContext = createContext<HandControlValue | null>(null)

export function useHandControl(): HandControlValue {
  const value = useContext(HandControlContext)
  if (value === null) {
    throw new Error('useHandControl must be used inside <HandControlProvider>')
  }
  return value
}
