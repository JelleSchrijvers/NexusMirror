import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { Settings } from './settings.ts'
import {
  DEFAULT_SETTINGS,
  loadSettings,
  parseSettings,
  saveSettings,
} from './settings.ts'

const defaults = {
  timeFormat: '24h',
  showDayProgress: true,
  handControl: false,
  handCount: 2,
  cameraIndex: 0,
}

// Replaces a global for one test and puts the original back afterwards.
let originalStorage: PropertyDescriptor | undefined

function replaceLocalStorage(value: unknown): void {
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    writable: true,
    value,
  })
}

const blockedStorage = {
  getItem: () => {
    throw new Error('storage blocked')
  },
  setItem: () => {
    throw new Error('storage blocked')
  },
}

describe('parseSettings', () => {
  it('returns the defaults when nothing is stored', () => {
    expect(parseSettings(null)).toEqual(defaults)
  })

  it('returns the defaults for text that is not JSON', () => {
    expect(parseSettings('{timeFormat:')).toEqual(defaults)
  })

  it('returns the defaults for JSON that is not an object', () => {
    for (const raw of ['"12h"', '42', 'true', 'null', '[1,2]']) {
      expect(parseSettings(raw)).toEqual(defaults)
    }
  })

  it('keeps a valid field when another field has the wrong type', () => {
    expect(parseSettings('{"timeFormat":12,"showDayProgress":false}')).toEqual({
      ...defaults,
      showDayProgress: false,
    })
    expect(parseSettings('{"timeFormat":"12h","showDayProgress":"no"}')).toEqual({
      ...defaults,
      timeFormat: '12h',
    })
  })

  it('falls back to the default for a time format it does not know', () => {
    expect(parseSettings('{"timeFormat":"13h"}')).toEqual(defaults)
  })

  it('drops unknown keys', () => {
    expect(parseSettings('{"timeFormat":"12h","theme":"dark"}')).toEqual({
      ...defaults,
      timeFormat: '12h',
    })
  })

  it('accepts only an integer from 0 to 9 as camera index', () => {
    for (const bad of ['-1', '10', '1.5', '"1"', 'null', 'true']) {
      expect(parseSettings(`{"cameraIndex":${bad}}`).cameraIndex).toBe(0)
    }
    expect(parseSettings('{"cameraIndex":3}').cameraIndex).toBe(3)
  })

  it('accepts only a boolean for hand control', () => {
    expect(parseSettings('{"handControl":"yes"}').handControl).toBe(false)
    expect(parseSettings('{"handControl":true}').handControl).toBe(true)
  })

  it('accepts only 1 or 2 as hand count', () => {
    for (const bad of ['0', '3', '"1"', 'true', 'null']) {
      expect(parseSettings(`{"handCount":${bad}}`).handCount).toBe(2)
    }
    expect(parseSettings('{"handCount":1}').handCount).toBe(1)
  })

  it('accepts a valid stored object', () => {
    const stored: Settings = {
      timeFormat: '12h',
      showDayProgress: false,
      handControl: true,
      handCount: 1,
      cameraIndex: 9,
    }
    expect(parseSettings(JSON.stringify(stored))).toEqual(stored)
  })
})

describe('loadSettings and saveSettings with blocked storage', () => {
  beforeEach(() => {
    originalStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  })

  afterEach(() => {
    if (originalStorage) {
      Object.defineProperty(globalThis, 'localStorage', originalStorage)
    } else {
      delete (globalThis as { localStorage?: unknown }).localStorage
    }
  })

  it('loadSettings falls back to the defaults when storage throws', () => {
    replaceLocalStorage(blockedStorage)
    expect(loadSettings()).toEqual(DEFAULT_SETTINGS)
  })

  it('saveSettings does not throw when storage throws', () => {
    replaceLocalStorage(blockedStorage)
    expect(() => saveSettings({ ...DEFAULT_SETTINGS, timeFormat: '12h' })).not.toThrow()
  })
})
