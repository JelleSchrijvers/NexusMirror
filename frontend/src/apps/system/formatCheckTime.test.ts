import { describe, expect, it } from 'vitest'
import { formatCheckTime } from './formatCheckTime.ts'

describe('formatCheckTime', () => {
  it('formats an evening time in 24h and 12h', () => {
    const date = new Date(2026, 11, 26, 20, 41, 7)
    expect(formatCheckTime(date, '24h')).toBe('20:41:07')
    expect(formatCheckTime(date, '12h')).toBe('8:41:07 PM')
  })

  it('formats midnight as 00:00 in 24h', () => {
    const date = new Date(2026, 11, 26, 0, 0, 5)
    expect(formatCheckTime(date, '24h')).toBe('00:00:05')
  })

  it('formats midnight as 12:00 AM in 12h', () => {
    const date = new Date(2026, 11, 26, 0, 0, 5)
    expect(formatCheckTime(date, '12h')).toBe('12:00:05 AM')
  })
})
