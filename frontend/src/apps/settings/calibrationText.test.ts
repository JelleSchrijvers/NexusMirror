import { describe, expect, it } from 'vitest'
import { calibrationText } from './calibrationText.ts'

describe('calibrationText', () => {
  it('says nothing while the backend has not reported', () => {
    expect(calibrationText(null)).toBeNull()
  })

  it('reports a camera without a saved calibration', () => {
    expect(calibrationText({ calibrated_at: null, summary: null })).toBe(
      'Not calibrated yet',
    )
  })

  it('shows the day of the saved calibration', () => {
    const info = { calibrated_at: '2026-12-27T12:00:00+01:00', summary: null }
    expect(calibrationText(info)).toBe('Calibrated 27 December')
  })
})
