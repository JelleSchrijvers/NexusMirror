import type { TimeFormat } from '../../settings/settings.ts'

// Intl formatters are costly to construct, so they are created once and reused.
const time24Formatter = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  // 'h23' keeps midnight as 00:00 instead of 24:00 on some engines.
  hourCycle: 'h23',
})

const time12Formatter = new Intl.DateTimeFormat('en-US', {
  hour: 'numeric',
  minute: '2-digit',
  second: '2-digit',
  hour12: true,
})

// Some engines put a narrow no-break space (U+202F) before AM/PM. Normalise
// it so the text matches what the user reads and what tests compare.
const SPECIAL_SPACES = /[\u00a0\u202f]/g

export function formatCheckTime(date: Date, timeFormat: TimeFormat): string {
  const formatter = timeFormat === '12h' ? time12Formatter : time24Formatter
  return formatter.format(date).replace(SPECIAL_SPACES, ' ')
}
