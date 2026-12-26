// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { SettingsProvider } from './SettingsProvider.tsx'
import { SETTINGS_STORAGE_KEY } from './settings.ts'
import { useSettings } from './settingsContext.ts'

// Shows the current time format and switches it to 12-hour when clicked.
function Probe() {
  const { settings, updateSettings } = useSettings()
  return (
    <button type="button" onClick={() => updateSettings({ timeFormat: '12h' })}>
      {settings.timeFormat}
    </button>
  )
}

function renderProvider() {
  return render(
    <SettingsProvider>
      <Probe />
    </SettingsProvider>,
  )
}

describe('SettingsProvider', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    cleanup()
  })

  it('stores a changed setting and reads it again after remount', () => {
    renderProvider()
    fireEvent.click(screen.getByRole('button'))

    const stored = JSON.parse(localStorage.getItem(SETTINGS_STORAGE_KEY) ?? '{}')
    expect(stored.timeFormat).toBe('12h')

    cleanup()
    renderProvider()
    expect(screen.getByRole('button').textContent).toBe('12h')
  })
})
