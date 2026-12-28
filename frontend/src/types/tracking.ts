// Messages on /ws/tracking. Keep in step with backend/app/schemas/tracking.py.

export const PROTOCOL_VERSION = 2

const STATES = ['off', 'starting', 'active', 'error'] as const
const ERRORS = [
  'camera_unavailable',
  'camera_lost',
  'model_missing',
  'tracking_failed',
] as const

export const SIDES = ['left', 'right'] as const
const STEPS = ['hands', 'reach', 'pinch', 'check'] as const
const HINTS = ['show_hands', 'hold_still', 'open_hand', 'too_unclear', 'reach_up', 'wrong_hand'] as const
const END_REASONS = ['saved', 'cancelled', 'timeout', 'failed'] as const
const REACHES = ['small', 'normal', 'large'] as const
const QUALITIES = ['clear', 'weak'] as const
const SMOOTHINGS = ['light', 'normal', 'strong'] as const

export type Side = (typeof SIDES)[number]
export type HandCount = 1 | 2
export type CalibrationStep = (typeof STEPS)[number]
export type CalibrationHint = (typeof HINTS)[number]
export type CalibrationEndReason = (typeof END_REASONS)[number]
export type CalibrationAction = 'start' | 'redo' | 'save' | 'cancel'
export type PinchQuality = (typeof QUALITIES)[number]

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
  hand: Side
  visible: boolean
  x: number
  y: number
  pinched: boolean
}

export interface HandClickMessage {
  v: typeof PROTOCOL_VERSION
  type: 'hand.click'
  hand: Side
  x: number
  y: number
}

export interface CalibrationProgressMessage {
  v: typeof PROTOCOL_VERSION
  type: 'calibration.progress'
  step: CalibrationStep
  // The hand being measured, if only one is.
  hand: Side | null
  // Completed items in this step, out of total.
  index: number
  total: number
  // 0..1 of the current item.
  progress: number
  // Screen position (0..1) of the current reach dot.
  target: { x: number; y: number } | null
  hint: CalibrationHint | null
  left_seen: boolean
  right_seen: boolean
}

export interface CalibrationEndedMessage {
  v: typeof PROTOCOL_VERSION
  type: 'calibration.ended'
  reason: CalibrationEndReason
}

export interface CalibrationSummary {
  reach: (typeof REACHES)[number]
  left_pinch: PinchQuality | null
  right_pinch: PinchQuality | null
  smoothing: (typeof SMOOTHINGS)[number]
}

// The saved calibration of the running camera. A summary without a date is the
// candidate that the check step is trying out.
export interface CalibrationInfo {
  calibrated_at: string | null
  summary: CalibrationSummary | null
}

export interface CalibrationInfoMessage extends CalibrationInfo {
  v: typeof PROTOCOL_VERSION
  type: 'calibration.info'
}

export type CalibrationMessage =
  | CalibrationProgressMessage
  | CalibrationEndedMessage
  | CalibrationInfoMessage

export type ServerMessage =
  | TrackingStatusMessage
  | HandPointerMessage
  | HandClickMessage
  | CalibrationMessage

export type ClientMessage =
  | {
      v: typeof PROTOCOL_VERSION
      type: 'tracking.start'
      camera: number
      hands: HandCount
    }
  | { v: typeof PROTOCOL_VERSION; type: 'tracking.stop' }
  | { v: typeof PROTOCOL_VERSION; type: `calibration.${CalibrationAction}` }

export function isCameraIndex(value: unknown): value is number {
  return Number.isInteger(value) && (value as number) >= 0 && (value as number) <= 9
}

function isScreenFraction(value: unknown): value is number {
  return typeof value === 'number' && value >= 0 && value <= 1
}

function isCount(value: unknown): value is number {
  return Number.isInteger(value) && (value as number) >= 0
}

function oneOf<T extends string>(known: readonly T[], value: unknown): value is T {
  return known.includes(value as T)
}

// undefined: not valid. null is a valid value in these fields.
function orNull<T extends string>(
  known: readonly T[],
  value: unknown,
): T | null | undefined {
  return value === null || oneOf(known, value) ? value : undefined
}

function parseTarget(value: unknown): { x: number; y: number } | null | undefined {
  if (value === null) {
    return null
  }
  if (typeof value !== 'object' || value === undefined) {
    return undefined
  }
  const { x, y } = value as Record<string, unknown>
  return isScreenFraction(x) && isScreenFraction(y) ? { x, y } : undefined
}

function parseSummary(value: unknown): CalibrationSummary | null | undefined {
  if (value === null) {
    return null
  }
  if (typeof value !== 'object' || value === undefined) {
    return undefined
  }
  const { reach, smoothing, ...pinch } = value as Record<string, unknown>
  const left = orNull(QUALITIES, pinch.left_pinch)
  const right = orNull(QUALITIES, pinch.right_pinch)
  if (
    !oneOf(REACHES, reach) ||
    !oneOf(SMOOTHINGS, smoothing) ||
    left === undefined ||
    right === undefined
  ) {
    return undefined
  }
  return { reach, left_pinch: left, right_pinch: right, smoothing }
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
      const { visible, pinched, hand } = message
      if (
        !oneOf(SIDES, hand) ||
        typeof visible !== 'boolean' ||
        typeof pinched !== 'boolean' ||
        !isScreenFraction(x) ||
        !isScreenFraction(y)
      ) {
        return null
      }
      return { v, type: 'hand.pointer', hand, visible, x, y, pinched }
    }
    case 'hand.click': {
      const { hand } = message
      return oneOf(SIDES, hand) && isScreenFraction(x) && isScreenFraction(y)
        ? { v, type: 'hand.click', hand, x, y }
        : null
    }
    case 'calibration.progress': {
      const { step, index, total, progress, left_seen, right_seen } = message
      const hand = orNull(SIDES, message.hand)
      const hint = orNull(HINTS, message.hint)
      const target = parseTarget(message.target)
      if (
        !oneOf(STEPS, step) ||
        hand === undefined ||
        hint === undefined ||
        target === undefined ||
        !isCount(index) ||
        !isCount(total) ||
        !isScreenFraction(progress) ||
        typeof left_seen !== 'boolean' ||
        typeof right_seen !== 'boolean'
      ) {
        return null
      }
      return {
        v,
        type: 'calibration.progress',
        step,
        hand,
        index,
        total,
        progress,
        target,
        hint,
        left_seen,
        right_seen,
      }
    }
    case 'calibration.ended':
      return oneOf(END_REASONS, message.reason)
        ? { v, type: 'calibration.ended', reason: message.reason }
        : null
    case 'calibration.info': {
      const { calibrated_at } = message
      const summary = parseSummary(message.summary)
      if (
        summary === undefined ||
        !(
          calibrated_at === null ||
          (typeof calibrated_at === 'string' && !Number.isNaN(Date.parse(calibrated_at)))
        )
      ) {
        return null
      }
      return { v, type: 'calibration.info', calibrated_at, summary }
    }
    default:
      return null
  }
}
