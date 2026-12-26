import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { Settings } from './settings.ts'
import {
  DEFAULT_SETTINGS,
  loadSettings,
  parseSettings,
  saveSettings,
} from './settings.ts'

const defaults = { timeFormat: '24h', showDayProgress: true }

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
      timeFormat: '24h',
      showDayProgress: false,
    })
    expect(parseSettings('{"timeFormat":"12h","showDayProgress":"no"}')).toEqual({
      timeFormat: '12h',
      showDayProgress: true,
    })
  })

  it('falls back to the default for a time format it does not know', () => {
    expect(parseSettings('{"timeFormat":"13h"}')).toEqual(defaults)
  })

  it('drops unknown keys', () => {
    expect(parseSettings('{"timeFormat":"12h","theme":"dark"}')).toEqual({
      timeFormat: '12h',
      showDayProgress: true,
    })
  })

  it('accepts a valid stored object', () => {
    const stored: Settings = { timeFormat: '12h', showDayProgress: false }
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
