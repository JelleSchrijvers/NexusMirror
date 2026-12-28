import { describe, expect, it } from 'vitest'
import {
  advanceCheck,
  CHECK_ROUNDS,
  CHECK_SPOTS,
  isCheckFinished,
  isReady,
  START_CHECK,
} from './check.ts'
import type { CheckState } from './check.ts'

function run(events: ('hit' | 'miss')[]): CheckState {
  return events.reduce(advanceCheck, START_CHECK)
}

describe('advanceCheck', () => {
  it('counts a hit and moves to the next button', () => {
    expect(advanceCheck(START_CHECK, 'hit')).toEqual({ round: 1, misses: 0, hits: 1 })
  })

  it('gives a button a second chance after one miss', () => {
    expect(advanceCheck(START_CHECK, 'miss')).toEqual({ round: 0, misses: 1, hits: 0 })
    expect(run(['miss', 'hit'])).toEqual({ round: 1, misses: 0, hits: 1 })
  })

  it('moves on after two misses without counting a hit', () => {
    expect(run(['miss', 'miss'])).toEqual({ round: 1, misses: 0, hits: 0 })
  })

  it('finishes after every button and ignores events afterwards', () => {
    const all = run(Array.from({ length: CHECK_ROUNDS }, () => 'hit'))
    expect(isCheckFinished(all)).toBe(true)
    expect(all.hits).toBe(CHECK_ROUNDS)
    expect(advanceCheck(all, 'hit')).toBe(all)
    expect(advanceCheck(all, 'miss')).toBe(all)
  })

  it('reports a mixed run by its hits', () => {
    const result = run(['hit', 'miss', 'miss', 'hit', 'hit', 'miss', 'hit', 'hit', 'miss', 'miss', 'hit', 'hit'])
    expect(isCheckFinished(result)).toBe(true)
    expect(result.hits).toBe(6)
  })
})

describe('isReady', () => {
  it('needs seven of the eight buttons', () => {
    expect(isReady(7)).toBe(true)
    expect(isReady(8)).toBe(true)
    expect(isReady(6)).toBe(false)
  })
})

describe('CHECK_SPOTS', () => {
  it('has one spot per round, all inside the screen with room for the button', () => {
    expect(CHECK_SPOTS).toHaveLength(CHECK_ROUNDS)
    for (const spot of CHECK_SPOTS) {
      expect(spot.x).toBeGreaterThan(0.1)
      expect(spot.x).toBeLessThan(0.9)
      expect(spot.y).toBeGreaterThan(0.1)
      expect(spot.y).toBeLessThan(0.9)
    }
  })

  it('has no two spots on top of each other', () => {
    CHECK_SPOTS.forEach((a, i) =>
      CHECK_SPOTS.forEach((b, j) => {
        if (i < j) {
          expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(0.1)
        }
      }),
    )
  })
})
