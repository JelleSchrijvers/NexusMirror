import { describe, expect, it } from 'vitest'
import { parseServerMessage } from './tracking.ts'

const status = { v: 1, type: 'tracking.status', state: 'active', error: null, camera: 0 }
const pointer = { v: 1, type: 'hand.pointer', visible: true, x: 0, y: 1, pinched: false }
const click = { v: 1, type: 'hand.click', x: 0.5, y: 0.5 }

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
      { ...click, v: 2 },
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
    expect(parseServerMessage('{"v":1,"type":"hand.click","x":1e999,"y":0}')).toBe(null)
  })
})
