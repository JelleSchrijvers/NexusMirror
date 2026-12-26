import { CLOCK_LOCALE } from '../../utils/time.ts'

export const WEEKDAY_LABELS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] as const

const COLUMNS = 7

// Created once, like the formatters in utils/time.ts.
const monthFormatter = new Intl.DateTimeFormat(CLOCK_LOCALE, {
  month: 'long',
  year: 'numeric',
})

export function formatMonth(date: Date): string {
  return monthFormatter.format(date)
}

// Returns the weeks of the month containing `date` (local time), Monday first.
// Cells before the 1st and after the last day are null. Always 4 to 6 rows.
export function monthGrid(date: Date): (number | null)[][] {
  const year = date.getFullYear()
  const month = date.getMonth()
  const daysInMonth = new Date(year, month + 1, 0).getDate()

  // getDay() is 0 for Sunday; shift so Monday is 0 and Sunday is 6.
  const leadingBlanks = (new Date(year, month, 1).getDay() + 6) % COLUMNS

  const cells: (number | null)[] = Array.from({ length: leadingBlanks }, () => null)
  for (let day = 1; day <= daysInMonth; day++) {
    cells.push(day)
  }
  while (cells.length % COLUMNS !== 0) {
    cells.push(null)
  }

  const weeks: (number | null)[][] = []
  for (let start = 0; start < cells.length; start += COLUMNS) {
    weeks.push(cells.slice(start, start + COLUMNS))
  }
  return weeks
}
