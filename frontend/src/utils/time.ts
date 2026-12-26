import type { TimeFormat } from '../settings/settings.ts'

export const CLOCK_LOCALE = 'en-GB'

const MS_PER_DAY = 24 * 60 * 60 * 1000

// Intl formatters are costly to construct, so they are created once and reused.
const timeFormatter = new Intl.DateTimeFormat(CLOCK_LOCALE, {
  hour: '2-digit',
  minute: '2-digit',
  // 'h23' keeps midnight as 00:00 instead of 24:00 on some engines.
  hourCycle: 'h23',
})

const weekdayFormatter = new Intl.DateTimeFormat(CLOCK_LOCALE, {
  weekday: 'long',
})

const dayMonthFormatter = new Intl.DateTimeFormat(CLOCK_LOCALE, {
  day: 'numeric',
  month: 'long',
})

// The 12h form omits AM/PM so the digits can be shown large; use
// formatDayPeriod for the period.
export function formatTime(date: Date, timeFormat: TimeFormat = '24h'): string {
  if (timeFormat === '24h') {
    return timeFormatter.format(date)
  }
  const hour = date.getHours() % 12 || 12
  return `${hour}:${String(date.getMinutes()).padStart(2, '0')}`
}

export function formatDayPeriod(date: Date): 'AM' | 'PM' {
  return date.getHours() < 12 ? 'AM' : 'PM'
}

export function formatWeekday(date: Date): string {
  return weekdayFormatter.format(date)
}

export function formatDayMonth(date: Date): string {
  return dayMonthFormatter.format(date)
}

// Fraction of the local calendar day that has passed, from 0 (midnight) up to
// but not including 1 (23:59:59). Milliseconds are ignored on purpose.
export function dayProgress(date: Date): number {
  const secondsIntoDay =
    date.getHours() * 3600 + date.getMinutes() * 60 + date.getSeconds()

  return secondsIntoDay / 86400
}

// ISO 8601 week number: weeks start on Monday, and week 1 is the week that
// contains the year's first Thursday. Consequently the last days of December
// can belong to week 1 of the next year, and early January to the last week
// of the previous year.
export function isoWeek(date: Date): number {
  // Build a UTC date from the LOCAL year/month/day. Differences between two
  // UTC midnights are exact multiples of a day, whereas differences between
  // local midnights are off by one hour on DST-change days (23h or 25h), which
  // would make the day count wrong. Using only the calendar fields avoids that.
  const day = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()))

  // getUTCDay() is 0 for Sunday; ISO numbers Monday as 1 through Sunday as 7.
  const isoWeekday = day.getUTCDay() || 7

  // Move to the Thursday of the same ISO week; that Thursday decides the year.
  day.setUTCDate(day.getUTCDate() + 4 - isoWeekday)

  const isoYear = day.getUTCFullYear()
  const yearStart = Date.UTC(isoYear, 0, 1)
  const dayOfYear = Math.round((day.getTime() - yearStart) / MS_PER_DAY) + 1

  return Math.ceil(dayOfYear / 7)
}

export function msUntilNextSecond(date: Date): number {
  return 1000 - date.getMilliseconds()
}
