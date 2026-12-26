// @vitest-environment jsdom
import type { ComponentType } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { MirrorApp } from '../types/mirrorApp.ts'
import { MirrorShell } from './MirrorShell.tsx'

const Icon = () => <span />

// Set by a test to make the Crasher app throw while it renders.
let crashing = false

function Alpha() {
  return <p>Alpha content</p>
}

function Beta() {
  return <p>Beta content</p>
}

// Handles Escape itself, the way a real app with a text field would.
function Guarded() {
  return (
    <input
      aria-label="Notes"
      onKeyDown={(event) => {
        if (event.key === 'Escape') {
          event.preventDefault()
        }
      }}
    />
  )
}

function Crasher() {
  if (crashing) {
    throw new Error('boom')
  }
  return <p>Crasher ready</p>
}

function builtin(id: string, name: string, component: ComponentType): MirrorApp {
  return { kind: 'builtin', id, name, description: `${name} app`, version: '0.0.1', icon: Icon, component }
}

const apps: MirrorApp[] = [
  builtin('alpha', 'Alpha', Alpha),
  builtin('beta', 'Beta', Beta),
  builtin('guarded', 'Guarded', Guarded),
  builtin('crasher', 'Crasher', Crasher),
  {
    kind: 'link',
    id: 'linky',
    name: 'Linky',
    description: 'A link app',
    version: '0.0.1',
    icon: Icon,
    url: 'https://example.com',
    display: 'window',
  },
]

function openLauncher(): void {
  fireEvent.click(screen.getByRole('button', { name: 'Apps' }))
}

function openApp(name: string): void {
  fireEvent.click(screen.getByRole('button', { name }))
}

function pressEscape(target: Window | Element = window): void {
  fireEvent.keyDown(target, { key: 'Escape' })
}

describe('MirrorShell', () => {
  afterEach(() => {
    cleanup()
    crashing = false
  })

  it('starts on the mirror with no app mounted', () => {
    render(<MirrorShell apps={apps} />)

    expect(screen.queryByRole('heading')).toBeNull()
    expect(document.querySelector('[data-app-id]')).toBeNull()
    expect(screen.getByRole('button', { name: 'Apps' })).not.toBeNull()
  })

  it('opens the launcher, then an app, and returns with Back and then Close', () => {
    render(<MirrorShell apps={apps} />)

    openLauncher()
    expect(screen.getByRole('heading', { name: 'Apps' })).not.toBeNull()

    openApp('Alpha')
    expect(screen.getByText('Alpha content')).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(screen.queryByText('Alpha content')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Apps' })).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('heading')).toBeNull()
    expect(screen.getByRole('button', { name: 'Apps' })).not.toBeNull()
  })

  it('takes Escape one step back at a time', () => {
    render(<MirrorShell apps={apps} />)
    openLauncher()
    openApp('Alpha')

    pressEscape()
    expect(screen.queryByText('Alpha content')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Apps' })).not.toBeNull()

    pressEscape()
    expect(screen.queryByRole('heading')).toBeNull()
    expect(screen.getByRole('button', { name: 'Apps' })).not.toBeNull()
  })

  it('ignores Escape that the app has already handled with preventDefault', () => {
    render(<MirrorShell apps={apps} />)
    openLauncher()
    openApp('Guarded')

    pressEscape(screen.getByRole('textbox', { name: 'Notes' }))
    expect(screen.getByRole('heading', { name: 'Guarded' })).not.toBeNull()

    pressEscape()
    expect(screen.getByRole('heading', { name: 'Apps' })).not.toBeNull()
  })

  it('moves focus to the first tile, the app heading, the tile again, then the Apps button', () => {
    render(<MirrorShell apps={apps} />)

    openLauncher()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Alpha' }))

    openApp('Alpha')
    expect(document.activeElement).toBe(screen.getByRole('heading', { name: 'Alpha' }))

    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Alpha' }))

    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Apps' }))
  })

  it('returns focus to the tile of the app that was left, not to the first one', () => {
    render(<MirrorShell apps={apps} />)
    openLauncher()
    openApp('Guarded')

    fireEvent.click(screen.getByRole('button', { name: 'Back' }))
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Guarded' }))
  })

  it('shows a stopped message for a crashing app and keeps the rest of the page', () => {
    const originalError = console.error
    console.error = () => {}
    try {
      render(
        <>
          <p>Sibling outside</p>
          <MirrorShell apps={apps} />
        </>,
      )
      openLauncher()

      crashing = true
      openApp('Crasher')
      expect(screen.getByText('This app stopped')).not.toBeNull()
      expect(screen.getByText('Sibling outside')).not.toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Back' }))
      openApp('Alpha')
      expect(screen.getByText('Alpha content')).not.toBeNull()

      fireEvent.click(screen.getByRole('button', { name: 'Back' }))
      crashing = false
      openApp('Crasher')
      expect(screen.queryByText('This app stopped')).toBeNull()
      expect(screen.getByText('Crasher ready')).not.toBeNull()
    } finally {
      console.error = originalError
    }
  })

  it('shows a placeholder for a link app', () => {
    render(<MirrorShell apps={apps} />)
    openLauncher()

    openApp('Linky')
    expect(screen.getByText('Link apps are not supported yet.')).not.toBeNull()
  })
})
