import { createContext, useContext } from 'react'
import type {
  CalibrationEndReason,
  CalibrationInfo,
  CalibrationProgressMessage,
  HandClickMessage,
  HandPointerMessage,
  TrackingStatus,
} from '../types/tracking.ts'

export type HandConnection = 'off' | 'connecting' | 'connected' | 'lost'

export type HandEvent = HandPointerMessage | HandClickMessage

export type HandListener = (event: HandEvent) => void

export interface CalibrationState {
  // True from startCalibration() until the run ends, also before the first progress.
  active: boolean
  progress: CalibrationProgressMessage | null
  // Null until the backend has reported it for the running camera.
  info: CalibrationInfo | null
  // Why the last run ended; cleared by startCalibration().
  lastEnded: CalibrationEndReason | null
}

export const NO_CALIBRATION: CalibrationState = {
  active: false,
  progress: null,
  info: null,
  lastEnded: null,
}

export interface HandControlState {
  connection: HandConnection
  tracking: TrackingStatus
}

export interface HandControlValue extends HandControlState {
  // Pointer events come 15 times a second, so they bypass React state: update
  // the DOM directly from the listener. Returns the unsubscribe function.
  subscribe: (listener: HandListener) => () => void
  // Progress arrives at most 15 times a second and only during a run, so it is
  // plain React state.
  calibration: CalibrationState
  // Does nothing unless tracking is active.
  startCalibration: () => void
  redoCalibration: () => void
  saveCalibration: () => void
  cancelCalibration: () => void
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
