import type { CalibrationInfo } from '../../types/tracking.ts'

// Null while the backend has not said what is saved: nothing is known then.
export function calibrationText(info: CalibrationInfo | null): string | null {
  if (info === null) {
    return null
  }
  if (info.calibrated_at === null) {
    return 'Not calibrated yet'
  }
  const day = new Date(info.calibrated_at).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'long',
  })
  return `Calibrated ${day}`
}
