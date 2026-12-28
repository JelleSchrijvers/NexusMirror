import { describe, expect, it } from 'vitest'
import { parseServerMessage } from './tracking.ts'

const status = { v: 2, type: 'tracking.status', state: 'active', error: null, camera: 0 }
const pointer = { v: 2, type: 'hand.pointer', hand: 'left', visible: true, x: 0, y: 1, pinched: false }
const click = { v: 2, type: 'hand.click', hand: 'right', x: 0.5, y: 0.5 }
const progress = {
  v: 2,
  type: 'calibration.progress',
  step: 'reach',
  hand: null,
  index: 1,
  total: 4,
  progress: 0.5,
  target: { x: 0.1, y: 0.9 },
  hint: 'hold_still',
  left_seen: true,
  right_seen: false,
}
const ended = { v: 2, type: 'calibration.ended', reason: 'saved' }
const summary = { reach: 'normal', left_pinch: 'weak', right_pinch: null, smoothing: 'light' }
const info = {
  v: 2,
  type: 'calibration.info',
  calibrated_at: '2026-12-27T12:00:00.123456+01:00',
  summary,
}

function parse(value: unknown) {
  return parseServerMessage(JSON.stringify(value))
}

describe('parseServerMessage', () => {
  it('accepts the three server messages and drops unknown keys', () => {
    for (const message of [status, pointer, click]) {
      expect(parse({ ...message, extra: 1 })).toEqual(message)
    }
    const failed = { ...status, state: 'error', error: 'camera_lost', camera: null }
    expect(parse(failed)).toEqual(failed)
  })

  it('rejects anything else', () => {
    expect(parseServerMessage('nope')).toBe(null)
    for (const bad of [
      null,
      7,
      [],
      { ...click, v: 1 },
      { ...click, hand: undefined },
      { ...pointer, hand: 'both' },
      { ...click, type: 'hand.wave' },
      { ...click, x: 1.01 },
      { ...click, y: -0.1 },
      { ...click, x: '0.5' },
      { ...click, x: null },
      { ...pointer, visible: 1 },
      { ...pointer, pinched: undefined },
      { ...status, state: 'busy' },
      { ...status, error: 'oops' },
      { ...status, error: undefined },
      { ...status, camera: 10 },
      { ...status, camera: 1.5 },
    ]) {
      expect(parse(bad)).toBe(null)
    }
  })

  it('rejects a number too large for JavaScript', () => {
    expect(parseServerMessage('{"v":2,"type":"hand.click","hand":"left","x":1e999,"y":0}')).toBe(null)
  })

  it('accepts the calibration messages', () => {
    const empty = { ...info, calibrated_at: null, summary: null }
    const bare = { ...progress, target: null, hint: null, hand: 'left' }
    for (const message of [progress, bare, ended, info, empty]) {
      expect(parse(message)).toEqual(message)
    }
  })

  it('rejects broken calibration messages', () => {
    for (const bad of [
      { ...progress, step: 'done' },
      { ...progress, hand: undefined },
      { ...progress, index: -1 },
      { ...progress, total: 1.5 },
      { ...progress, progress: 2 },
      { ...progress, target: { x: 2, y: 0 } },
      { ...progress, target: undefined },
      { ...progress, hint: 'wave' },
      { ...progress, left_seen: 1 },
      { ...ended, reason: 'done' },
      { ...info, calibrated_at: 'soon' },
      { ...info, summary: { ...summary, reach: 'huge' } },
      { ...info, summary: { ...summary, left_pinch: undefined } },
    ]) {
      expect(parse(bad)).toBe(null)
    }
  })
})
