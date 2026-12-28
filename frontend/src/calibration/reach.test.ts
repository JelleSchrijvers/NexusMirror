import { describe, expect, it } from 'vitest'
import { advanceReach, REACH_SPOTS, reachSpotIndex } from './reach.ts'

describe('reachSpotIndex', () => {
  it('finds the dot the target is at, whatever the order of the dots', () => {
    REACH_SPOTS.forEach((spot, index) => {
      expect(reachSpotIndex({ x: spot.x, y: spot.y })).toBe(index)
    })
  })

  it('tolerates a target a little off the dot', () => {
    expect(reachSpotIndex({ x: 0.9, y: 0.93 })).toBe(2)
  })

  it('has no dot when there is no target', () => {
    expect(reachSpotIndex(null)).toBeNull()
  })
})

describe('advanceReach', () => {
  it('remembers a dot as done once the backend points at another one', () => {
    let history = advanceReach(null, 0, 0)
    history = advanceReach(history, 1, 1)
    expect(history).toEqual({ index: 1, active: 1, done: [0] })
  })

  it('keeps the same object when nothing changed', () => {
    const history = advanceReach(null, 0, 0)
    expect(advanceReach(history, 0, 0)).toBe(history)
  })

  it('starts again after a redo, when the count goes down', () => {
    let history = advanceReach(null, 0, 0)
    history = advanceReach(history, 2, 3)
    history = advanceReach(history, 0, 0)
    expect(history).toEqual({ index: 0, active: 0, done: [] })
  })

  it('lists each done dot once, even when the backend jumps back to one', () => {
    let history = advanceReach(null, 0, 0)
    history = advanceReach(history, 1, 1)
    history = advanceReach(history, 1, 0)
    history = advanceReach(history, 2, 1)
    expect(history.done.sort()).toEqual([0, 1])
  })
})
