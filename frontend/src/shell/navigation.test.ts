import { describe, expect, it } from 'vitest'
import type { View } from './navigation.ts'
import { initialView, navigationReducer } from './navigation.ts'

const mirror: View = { name: 'mirror' }
const launcher: View = { name: 'launcher' }
const app: View = { name: 'app', appId: 'clock' }

describe('navigationReducer', () => {
  it('starts on the mirror', () => {
    expect(initialView).toEqual({ name: 'mirror' })
  })

  it('openLauncher shows the launcher from every view', () => {
    for (const view of [mirror, launcher, app]) {
      expect(navigationReducer(view, { type: 'openLauncher' })).toEqual({ name: 'launcher' })
    }
  })

  it('openApp shows the requested app from every view', () => {
    for (const view of [mirror, launcher, app]) {
      expect(navigationReducer(view, { type: 'openApp', appId: 'notes' })).toEqual({
        name: 'app',
        appId: 'notes',
      })
    }
  })

  it('back from the mirror returns the same object', () => {
    expect(navigationReducer(mirror, { type: 'back' })).toBe(mirror)
  })

  it('back from the launcher returns to the mirror', () => {
    expect(navigationReducer(launcher, { type: 'back' })).toEqual({ name: 'mirror' })
  })

  it('back from an app returns to the launcher', () => {
    expect(navigationReducer(app, { type: 'back' })).toEqual({ name: 'launcher' })
  })

  it('close from the mirror returns the same object', () => {
    expect(navigationReducer(mirror, { type: 'close' })).toBe(mirror)
  })

  it('close from the launcher or an app returns to the mirror', () => {
    expect(navigationReducer(launcher, { type: 'close' })).toEqual({ name: 'mirror' })
    expect(navigationReducer(app, { type: 'close' })).toEqual({ name: 'mirror' })
  })
})
