import { describe, expect, it } from 'vitest'
import {
  dayProgress,
  formatDayMonth,
  formatDayPeriod,
  formatTime,
  formatWeekday,
  isoWeek,
  msUntilNextSecond,
} from './time.ts'

describe('formatTime', () => {
  it('formats an evening time as 24-hour HH:MM', () => {
    expect(formatTime(new Date(2026, 11, 26, 18, 42))).toBe('18:42')
  })

  it('shows midnight as 00:00, not 24:00', () => {
    expect(formatTime(new Date(2026, 11, 26, 0, 0))).toBe('00:00')
  })

  it('pads single-digit hours and minutes with a leading zero', () => {
    expect(formatTime(new Date(2026, 11, 26, 9, 5))).toBe('09:05')
  })
})

describe('formatTime in 12-hour format', () => {
  it('shows 0:05 as 12:05', () => {
    expect(formatTime(new Date(2026, 11, 26, 0, 5), '12h')).toBe('12:05')
  })

  it('shows 12:00 as 12:00', () => {
    expect(formatTime(new Date(2026, 11, 26, 12, 0), '12h')).toBe('12:00')
  })

  it('shows 20:42 as 8:42 without a leading zero', () => {
    expect(formatTime(new Date(2026, 11, 26, 20, 42), '12h')).toBe('8:42')
  })
})

describe('formatDayPeriod', () => {
  it('returns AM before noon', () => {
    expect(formatDayPeriod(new Date(2026, 11, 26, 0, 5))).toBe('AM')
    expect(formatDayPeriod(new Date(2026, 11, 26, 11, 59))).toBe('AM')
  })

  it('returns PM from noon onwards', () => {
    expect(formatDayPeriod(new Date(2026, 11, 26, 12, 0))).toBe('PM')
    expect(formatDayPeriod(new Date(2026, 11, 26, 20, 42))).toBe('PM')
  })
})

describe('formatWeekday', () => {
  it('returns the English weekday name', () => {
    expect(formatWeekday(new Date(2026, 11, 26, 18, 42))).toBe('Saturday')
  })
})

describe('formatDayMonth', () => {
  it('returns day and month name without commas', () => {
    expect(formatDayMonth(new Date(2026, 11, 26, 18, 42))).toBe('26 December')
  })
})

describe('dayProgress', () => {
  it('is 0 at midnight', () => {
    expect(dayProgress(new Date(2026, 11, 26, 0, 0, 0))).toBe(0)
  })

  it('is 0.5 at noon', () => {
    expect(dayProgress(new Date(2026, 11, 26, 12, 0, 0))).toBe(0.5)
  })

  it('stays below 1 at 23:59:59', () => {
    const progress = dayProgress(new Date(2026, 11, 26, 23, 59, 59))

    expect(progress).toBeLessThan(1)
    expect(progress).toBeGreaterThan(0.99)
  })
})

describe('isoWeek', () => {
  it('returns 52 for Saturday 2026-12-26', () => {
    expect(isoWeek(new Date(2026, 11, 26))).toBe(52)
  })

  it('returns 53 for Monday 2026-12-28, the last week of 2026', () => {
    expect(isoWeek(new Date(2026, 11, 28))).toBe(53)
  })

  it('returns 53 for Friday 2027-01-01, which still belongs to 2026', () => {
    expect(isoWeek(new Date(2027, 0, 1))).toBe(53)
  })

  it('returns 1 for Monday 2027-01-04', () => {
    expect(isoWeek(new Date(2027, 0, 4))).toBe(1)
  })

  it('returns 1 for Monday 2024-12-30, which belongs to 2025 week 1', () => {
    expect(isoWeek(new Date(2024, 11, 30))).toBe(1)
  })

  it('returns 14 for 2026-03-30, the day after the EU DST change', () => {
    expect(isoWeek(new Date(2026, 2, 30))).toBe(14)
  })
})

describe('msUntilNextSecond', () => {
  it('returns a full second when the time is on the second boundary', () => {
    expect(msUntilNextSecond(new Date(2026, 11, 26, 18, 42, 5, 0))).toBe(1000)
  })

  it('returns the remaining milliseconds in the current second', () => {
    expect(msUntilNextSecond(new Date(2026, 11, 26, 18, 42, 5, 250))).toBe(750)
  })

  it('returns 1 at the last millisecond of a second', () => {
    expect(msUntilNextSecond(new Date(2026, 11, 26, 18, 42, 5, 999))).toBe(1)
  })
})
