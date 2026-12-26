// @vitest-environment jsdom
import { cleanup, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { SETTINGS_STORAGE_KEY } from '../../settings/settings.ts'
import { SettingsProvider } from '../../settings/SettingsProvider.tsx'
import { OrbitClock } from './OrbitClock.tsx'

function renderedText(): string {
  render(
    <SettingsProvider>
      <OrbitClock />
    </SettingsProvider>,
  )
  return document.body.textContent ?? ''
}

describe('OrbitClock', () => {
  beforeEach(() => {
    localStorage.clear()
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 11, 26, 20, 42, 0))
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    localStorage.clear()
  })

  it('shows 24-hour time by default', () => {
    const text = renderedText()
    expect(text).toContain('20:42')
    expect(text).not.toContain('PM')
  })

  it('follows the stored 12-hour setting', () => {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify({ timeFormat: '12h' }))
    const text = renderedText()
    expect(text).toContain('8:42')
    expect(text).not.toContain('20:42')
    expect(text).toContain('PM')
  })
})
