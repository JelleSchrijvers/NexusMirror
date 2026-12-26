import { describe, expect, it } from 'vitest'
import { mirrorApps } from './registry.ts'

describe('mirrorApps', () => {
  it('has a unique id for every app', () => {
    const ids = mirrorApps.map((app) => app.id)
    expect(new Set(ids).size).toBe(ids.length)
  })

  it('gives every app a name, description and version', () => {
    for (const app of mirrorApps) {
      expect(app.name.trim()).not.toBe('')
      expect(app.description.trim()).not.toBe('')
      expect(app.version.trim()).not.toBe('')
    }
  })
})
