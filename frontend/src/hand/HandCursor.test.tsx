// @vitest-environment jsdom
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { act, cleanup, render } from '@testing-library/react'
import type { HandEvent, HandControlValue } from './handControlContext.ts'
import {
  HandControlContext,
  NO_CALIBRATION,
  TRACKING_OFF,
} from './handControlContext.ts'
import { HandCursor } from './HandCursor.tsx'

// jsdom's window is 1024 x 768, so a hand at 0.5 / 0.5 is at (512, 384).
let listeners: ((event: HandEvent) => void)[] = []

function fakeValue(): HandControlValue {
  return {
    connection: 'connected',
    calibration: NO_CALIBRATION,
    startCalibration: () => {},
    redoCalibration: () => {},
    saveCalibration: () => {},
    cancelCalibration: () => {},
    tracking: { ...TRACKING_OFF, state: 'active' },
    subscribe: (listener) => {
      listeners.push(listener)
      return () => {
        listeners = listeners.filter((known) => known !== listener)
      }
    },
  }
}

function send(event: HandEvent): void {
  act(() => {
    for (const listener of [...listeners]) {
      listener(event)
    }
  })
}

function pointer(
  x: number,
  y: number,
  extra: { visible?: boolean; pinched?: boolean; hand?: 'left' | 'right' } = {},
): HandEvent {
  return {
    v: 2,
    type: 'hand.pointer',
    hand: extra.hand ?? 'left',
    visible: extra.visible ?? true,
    x,
    y,
    pinched: extra.pinched ?? false,
  }
}

function placeAt(button: HTMLElement, left: number, top: number, width = 100, height = 60) {
  button.getBoundingClientRect = () =>
    ({
      left,
      top,
      width,
      height,
      right: left + width,
      bottom: top + height,
      x: left,
      y: top,
      toJSON: () => ({}),
    }) as DOMRect
}

function renderCursor(...children: ReactNode[]) {
  return render(
    <HandControlContext value={fakeValue()}>
      {children}
      <HandCursor />
    </HandControlContext>,
  )
}

describe('HandCursor', () => {
  afterEach(() => {
    cleanup()
    listeners = []
  })

  it('clicks exactly the button under the hand, once', () => {
    let clicks = 0
    const { getByText } = renderCursor(
      <button type="button" onClick={() => (clicks += 1)}>
        target
      </button>,
    )
    placeAt(getByText('target'), 462, 354)
    send({ v: 2, type: 'hand.click', hand: 'left', x: 0.5, y: 0.5 })
    expect(clicks).toBe(1)
    expect(document.activeElement).toBe(getByText('target'))
  })

  it('counts two hands pinching one button at once as one click', async () => {
    let clicks = 0
    const { getByText } = renderCursor(
      <button type="button" onClick={() => (clicks += 1)}>
        target
      </button>,
    )
    placeAt(getByText('target'), 462, 354)
    send({ v: 2, type: 'hand.click', hand: 'left', x: 0.5, y: 0.5 })
    send({ v: 2, type: 'hand.click', hand: 'right', x: 0.5, y: 0.5 })
    expect(clicks).toBe(1)
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 320))
    })
    send({ v: 2, type: 'hand.click', hand: 'right', x: 0.5, y: 0.5 })
    expect(clicks).toBe(2)
  })

  it('neither marks nor clicks a button that is closed to the hand', () => {
    let clicks = 0
    const { getByText } = renderCursor(
      <button type="button" data-no-hand onClick={() => (clicks += 1)}>
        keep
      </button>,
    )
    placeAt(getByText('keep'), 462, 354)
    send(pointer(0.5, 0.5))
    send({ v: 2, type: 'hand.click', hand: 'left', x: 0.5, y: 0.5 })
    expect(clicks).toBe(0)
    expect(getByText('keep').hasAttribute('data-hand-target')).toBe(false)
  })

  it('does nothing when no button is under the hand', () => {
    let clicks = 0
    const { getByText } = renderCursor(
      <button type="button" onClick={() => (clicks += 1)}>
        far
      </button>,
    )
    placeAt(getByText('far'), 0, 0)
    send({ v: 2, type: 'hand.click', hand: 'left', x: 0.5, y: 0.5 })
    expect(clicks).toBe(0)
  })

  it('moves the target marker with the pointer and removes it when the hand is hidden', () => {
    const { getByText, container } = renderCursor(
      <button type="button">one</button>,
      <button type="button">two</button>,
    )
    const one = getByText('one')
    const two = getByText('two')
    placeAt(one, 0, 0)
    placeAt(two, 500, 0)

    send(pointer(0.05, 0.05))
    expect(one.hasAttribute('data-hand-target')).toBe(true)
    expect(two.hasAttribute('data-hand-target')).toBe(false)

    send(pointer(0.5, 0.05))
    expect(one.hasAttribute('data-hand-target')).toBe(false)
    expect(two.hasAttribute('data-hand-target')).toBe(true)

    send(pointer(0.5, 0.05, { visible: false }))
    expect(two.hasAttribute('data-hand-target')).toBe(false)
    const ring = container.querySelector<HTMLElement>('[aria-hidden="true"]')
    expect(ring?.hidden).toBe(true)
  })

  it('places the ring at the pointer and marks a pinch', () => {
    const { container } = renderCursor()
    send(pointer(0.25, 0.5, { pinched: true }))
    const ring = container.querySelector<HTMLElement>('[aria-hidden="true"]')
    expect(ring?.hidden).toBe(false)
    expect(ring?.style.transform).toBe('translate(256px, 384px) translate(-50%, -50%)')
    expect(ring?.hasAttribute('data-pinched')).toBe(true)
  })

  it('gives each hand its own ring, target and click', () => {
    const clicks: string[] = []
    const { getByText, container } = renderCursor(
      <button type="button" onClick={() => clicks.push('one')}>
        one
      </button>,
      <button type="button" onClick={() => clicks.push('two')}>
        two
      </button>,
    )
    const one = getByText('one')
    const two = getByText('two')
    placeAt(one, 0, 0)
    placeAt(two, 500, 0)
    const ring = (hand: string) =>
      container.querySelector<HTMLElement>(`[data-hand="${hand}"]`)

    send(pointer(0.05, 0.05, { hand: 'left' }))
    send(pointer(0.5, 0.05, { hand: 'right', pinched: true }))
    expect(one.getAttribute('data-hand-target')).toBe('left')
    expect(two.getAttribute('data-hand-target')).toBe('right')
    expect(ring('left')?.hasAttribute('data-pinched')).toBe(false)
    expect(ring('right')?.hasAttribute('data-pinched')).toBe(true)

    send({ v: 2, type: 'hand.click', hand: 'right', x: 0.5, y: 0.05 })
    send({ v: 2, type: 'hand.click', hand: 'left', x: 0.05, y: 0.05 })
    expect(clicks).toEqual(['two', 'one'])

    send(pointer(0.5, 0.05, { hand: 'left', visible: false }))
    expect(one.hasAttribute('data-hand-target')).toBe(false)
    expect(two.getAttribute('data-hand-target')).toBe('right')
    expect(ring('left')?.hidden).toBe(true)
    expect(ring('right')?.hidden).toBe(false)
  })

  it('keeps a shared button marked while one hand still points at it', () => {
    const { getByText } = renderCursor(<button type="button">shared</button>)
    const button = getByText('shared')
    placeAt(button, 0, 0)
    for (const [leaver, stayer] of [
      ['left', 'right'],
      ['right', 'left'],
    ] as const) {
      send(pointer(0.05, 0.05, { hand: 'left' }))
      send(pointer(0.05, 0.05, { hand: 'right' }))
      send(pointer(0.9, 0.9, { hand: leaver }))
      expect(button.getAttribute('data-hand-target')).toBe(stayer)
      send(pointer(0.9, 0.9, { hand: stayer }))
      expect(button.hasAttribute('data-hand-target')).toBe(false)
    }
  })

  it('removes the target marker when it unmounts', () => {
    const { getByText, unmount } = renderCursor(<button type="button">gone</button>)
    const button = getByText('gone')
    placeAt(button, 0, 0)
    send(pointer(0.05, 0.05))
    expect(button.hasAttribute('data-hand-target')).toBe(true)
    unmount()
    expect(button.hasAttribute('data-hand-target')).toBe(false)
    expect(listeners.length).toBe(0)
  })
})
