import { describe, expect, it } from 'vitest'
import { arcPath } from './ring.ts'

describe('arcPath', () => {
  it('draws a short visible arc at 0 instead of an empty one', () => {
    expect(arcPath(0, 100)).toBe('M0 -100A100 100 0 0 1 6.3 -99.8')
  })

  it('ends at 3 o\'clock for a quarter', () => {
    expect(arcPath(0.25, 100)).toBe('M0 -100A100 100 0 0 1 100.0 -0.0')
  })

  it('ends at 6 o\'clock for a half, still as the short arc', () => {
    expect(arcPath(0.5, 100)).toBe('M0 -100A100 100 0 0 1 0.0 100.0')
  })

  it('takes the large arc to 9 o\'clock for three quarters', () => {
    expect(arcPath(0.75, 100)).toBe('M0 -100A100 100 0 1 1 -100.0 0.0')
  })

  it('never ends on its own start point near or at 1', () => {
    const almostFull = 'M0 -344A344 344 0 1 1 -2.2 -344.0'

    expect(arcPath(86399 / 86400, 344)).toBe(almostFull)
    expect(arcPath(1, 344)).toBe(almostFull)
  })
})
