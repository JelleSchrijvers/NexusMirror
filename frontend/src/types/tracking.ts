// Messages on /ws/tracking. Keep in step with backend/app/schemas/tracking.py.

export const PROTOCOL_VERSION = 1

const STATES = ['off', 'starting', 'active', 'error'] as const
const ERRORS = [
  'camera_unavailable',
  'camera_lost',
  'model_missing',
  'tracking_failed',
] as const

export type TrackingState = (typeof STATES)[number]
export type TrackingError = (typeof ERRORS)[number]

export interface TrackingStatus {
  state: TrackingState
  error: TrackingError | null
  camera: number | null
}

export interface TrackingStatusMessage extends TrackingStatus {
  v: typeof PROTOCOL_VERSION
  type: 'tracking.status'
}

// x and y: 0..1 of the screen, origin top-left, already mirrored and smoothed.
export interface HandPointerMessage {
  v: typeof PROTOCOL_VERSION
  type: 'hand.pointer'
  visible: boolean
  x: number
  y: number
  pinched: boolean
}

export interface HandClickMessage {
  v: typeof PROTOCOL_VERSION
  type: 'hand.click'
  x: number
  y: number
}

export type ServerMessage =
  | TrackingStatusMessage
  | HandPointerMessage
  | HandClickMessage

export type ClientMessage =
  | { v: typeof PROTOCOL_VERSION; type: 'tracking.start'; camera: number }
  | { v: typeof PROTOCOL_VERSION; type: 'tracking.stop' }

export function isCameraIndex(value: unknown): value is number {
  return Number.isInteger(value) && (value as number) >= 0 && (value as number) <= 9
}

function isScreenFraction(value: unknown): value is number {
  return typeof value === 'number' && value >= 0 && value <= 1
}

export function parseServerMessage(raw: string): ServerMessage | null {
  let value: unknown
  try {
    value = JSON.parse(raw)
  } catch {
    return null
  }
  if (typeof value !== 'object' || value === null) {
    return null
  }
  const message = value as Record<string, unknown>
  if (message.v !== PROTOCOL_VERSION) {
    return null
  }
  const v = PROTOCOL_VERSION
  const { x, y } = message

  switch (message.type) {
    case 'tracking.status': {
      const state = STATES.find((known) => known === message.state)
      const error =
        message.error === null ? null : ERRORS.find((known) => known === message.error)
      const camera = message.camera
      if (
        state === undefined ||
        error === undefined ||
        !(camera === null || isCameraIndex(camera))
      ) {
        return null
      }
      return { v, type: 'tracking.status', state, error, camera }
    }
    case 'hand.pointer': {
      const { visible, pinched } = message
      if (
        typeof visible !== 'boolean' ||
        typeof pinched !== 'boolean' ||
        !isScreenFraction(x) ||
        !isScreenFraction(y)
      ) {
        return null
      }
      return { v, type: 'hand.pointer', visible, x, y, pinched }
    }
    case 'hand.click':
      return isScreenFraction(x) && isScreenFraction(y)
        ? { v, type: 'hand.click', x, y }
        : null
    default:
      return null
  }
}
