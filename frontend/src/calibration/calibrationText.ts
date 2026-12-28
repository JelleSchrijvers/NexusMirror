import type {
  CalibrationEndReason,
  CalibrationHint,
  CalibrationStep,
  CalibrationSummary,
  Side,
} from '../types/tracking.ts'
import { CHECK_ROUNDS, isReady } from './check.ts'

const COUNT_WORDS = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten']

// Digits past ten read worse than words in a heading, but never happen in practice.
export function countWord(count: number): string {
  return COUNT_WORDS[count] ?? String(count)
}

const STEP_NUMBER: Record<CalibrationStep, number> = { hands: 1, reach: 2, pinch: 3, check: 4 }

export function stepLabel(step: CalibrationStep): string {
  return `Step ${STEP_NUMBER[step]} of 4`
}

export function headingFor(
  step: CalibrationStep,
  options: { handCount: 1 | 2; total: number } = { handCount: 2, total: 0 },
): string {
  switch (step) {
    case 'hands':
      return options.handCount === 1 ? 'Hold up one hand' : 'Hold up both hands'
    case 'reach':
      return 'Point at the dot'
    case 'pinch':
      return `Pinch ${countWord(options.total)} times`
    case 'check':
      return 'Try it'
  }
}

export function subtitleFor(step: CalibrationStep): string {
  switch (step) {
    case 'hands':
      return 'Open and relaxed, not crossed, where you normally stand'
    case 'reach':
      return 'Move only as far as feels comfortable, then hold still'
    case 'pinch':
      return 'Thumb and index finger together, then open'
    case 'check':
      return 'Press each test button with your hand'
  }
}

// What the user should do right now. Empty when the backend has no hint.
export function hintText(step: CalibrationStep, hint: CalibrationHint | null): string {
  if (hint === null) {
    return ''
  }
  if (hint === 'too_unclear') {
    switch (step) {
      case 'reach':
        return "That did not fit. Let's try again"
      case 'pinch':
        return 'Not clear enough. Pinch a little further'
      default:
        return 'Show your hands'
    }
  }
  if (hint === 'reach_up') {
    return 'Reach up toward the dot'
  }
  if (hint === 'wrong_hand') {
    return 'That is your other hand. Crossed at the start? Cancel and retry'
  }
  if (hint === 'hold_still') {
    return 'Hold still'
  }
  if (hint === 'open_hand') {
    return step === 'hands' ? 'Open your hands' : 'Open your hand'
  }
  return step === 'hands' ? 'Show your hands' : 'Show your hand'
}

export function sideName(side: Side): string {
  return side === 'left' ? 'Left' : 'Right'
}

export function seenText(side: Side, seen: boolean): string {
  return `${sideName(side)} hand ${seen ? 'seen' : 'not seen'}`
}

// Reach counts the dot being pointed at; pinch counts the pinches already done.
export function reachCountText(index: number, total: number): string {
  return `Dot ${index + 1} of ${total}`
}

export function pinchCountText(index: number, total: number): string {
  return `${index} of ${total}`
}

const REACH_WORDS: Record<CalibrationSummary['reach'], string> = {
  small: 'Set to a closer reach',
  normal: 'Set to your arms',
  large: 'Set to a wide reach',
}

const SMOOTHING_WORDS: Record<CalibrationSummary['smoothing'], string> = {
  light: 'Quick to respond',
  normal: 'Balanced',
  strong: 'A little more smoothing',
}

function pinchWord(quality: 'clear' | 'weak'): string {
  return quality === 'clear' ? 'Clear' : 'Needs a firmer pinch'
}

export interface SummaryRow {
  label: string
  value: string
}

// A pinch row is left out when that hand was not measured.
export function summaryRows(summary: CalibrationSummary | null): SummaryRow[] {
  const rows: SummaryRow[] = [
    { label: 'Reach', value: summary ? REACH_WORDS[summary.reach] : 'Not measured' },
  ]
  if (summary?.left_pinch) {
    rows.push({ label: 'Left pinch', value: pinchWord(summary.left_pinch) })
  }
  if (summary?.right_pinch) {
    rows.push({ label: 'Right pinch', value: pinchWord(summary.right_pinch) })
  }
  rows.push({
    label: 'Steadiness',
    value: summary ? SMOOTHING_WORDS[summary.smoothing] : 'Not measured',
  })
  return rows
}

export function resultHeading(hits: number): string {
  return isReady(hits) ? 'Ready to use' : 'Not quite there yet'
}

export function resultCountText(hits: number): string {
  return `You hit ${hits} of ${CHECK_ROUNDS} test buttons`
}

export function checkCountText(round: number): string {
  return `Button ${round + 1} of ${CHECK_ROUNDS}`
}

// `saving`: the run failed after the user pressed Save.
export function endedText(
  reason: Exclude<CalibrationEndReason, 'cancelled'>,
  saving = false,
): string {
  switch (reason) {
    case 'saved':
      return 'Saved'
    case 'timeout':
      return 'Stopped: calibration took too long'
    case 'failed':
      return saving
        ? 'Saving failed. Your old settings are unchanged.'
        : 'Calibration stopped. Your old settings are unchanged.'
  }
}
