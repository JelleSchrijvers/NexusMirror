// The "Try it" step: the user presses test buttons with the hand, one at a time.

export const CHECK_ROUNDS = 8
// A button is skipped after this many hand clicks that missed it.
export const MISSES_PER_ROUND = 2
export const READY_HITS = 7

// Fractions of the screen, centre of each button. Corners and centre are covered
// so the whole screen gets used; the header and Cancel sit clear of all of them.
export const CHECK_SPOTS: readonly { x: number; y: number }[] = [
  { x: 0.14, y: 0.2 },
  { x: 0.86, y: 0.22 },
  { x: 0.5, y: 0.5 },
  { x: 0.14, y: 0.5 },
  { x: 0.86, y: 0.6 },
  { x: 0.7, y: 0.45 },
  { x: 0.14, y: 0.84 },
  { x: 0.86, y: 0.84 },
]

export interface CheckState {
  // Zero-based index of the button on screen; CHECK_ROUNDS once all are done.
  round: number
  misses: number
  hits: number
}

export const START_CHECK: CheckState = { round: 0, misses: 0, hits: 0 }

export type CheckEvent = 'hit' | 'miss'

export function advanceCheck(state: CheckState, event: CheckEvent): CheckState {
  if (isCheckFinished(state)) {
    return state
  }
  if (event === 'hit') {
    return { round: state.round + 1, misses: 0, hits: state.hits + 1 }
  }
  const misses = state.misses + 1
  if (misses >= MISSES_PER_ROUND) {
    return { round: state.round + 1, misses: 0, hits: state.hits }
  }
  return { ...state, misses }
}

export function isCheckFinished(state: CheckState): boolean {
  return state.round >= CHECK_ROUNDS
}

export function isReady(hits: number): boolean {
  return hits >= READY_HITS
}
