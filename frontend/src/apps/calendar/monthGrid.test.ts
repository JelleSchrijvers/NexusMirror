import { describe, expect, it } from 'vitest'
import { monthGrid } from './monthGrid.ts'

function flatDays(weeks: (number | null)[][]): number[] {
  return weeks.flat().filter((day): day is number => day !== null)
}

describe('monthGrid', () => {
  it('lays out December 2026, which starts on a Tuesday, in 5 rows', () => {
    const weeks = monthGrid(new Date(2026, 11, 15))

    expect(weeks).toHaveLength(5)
    expect(weeks[0]).toEqual([null, 1, 2, 3, 4, 5, 6])
    expect(weeks[4]).toEqual([28, 29, 30, 31, null, null, null])
  })

  it('lays out August 2026, which starts on a Saturday, in 6 rows', () => {
    const weeks = monthGrid(new Date(2026, 7, 1))

    expect(weeks).toHaveLength(6)
    expect(weeks[0]).toEqual([null, null, null, null, null, 1, 2])
  })

  it('lays out February 2027, which starts on a Monday, in exactly 4 rows', () => {
    const weeks = monthGrid(new Date(2027, 1, 10))

    expect(weeks).toHaveLength(4)
    expect(weeks[0]).toEqual([1, 2, 3, 4, 5, 6, 7])
    expect(weeks[3]).toEqual([22, 23, 24, 25, 26, 27, 28])
  })

  it('includes 29 days for February 2028', () => {
    const days = flatDays(monthGrid(new Date(2028, 1, 1)))

    expect(days).toHaveLength(29)
    expect(days[days.length - 1]).toBe(29)
  })

  it('gives every row exactly 7 cells', () => {
    for (let month = 0; month < 12; month++) {
      for (const week of monthGrid(new Date(2026, month, 1))) {
        expect(week).toHaveLength(7)
      }
    }
  })
})
