// @vitest-environment jsdom
import type { ReactNode } from 'react'
import { afterEach, describe, expect, it } from 'vitest'
import { act, cleanup, render } from '@testing-library/react'
import type { HandEvent, HandControlValue } from './handControlContext.ts'
import { HandControlContext, TRACKING_OFF } from './handControlContext.ts'
import { HandCursor } from './HandCursor.tsx'

// jsdom's window is 1024 x 768, so a hand at 0.5 / 0.5 is at (512, 384).
let listeners: ((event: HandEvent) => void)[] = []

function fakeValue(): HandControlValue {
  return {
    connection: 'connected',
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

function pointer(x: number, y: number, extra: { visible?: boolean; pinched?: boolean } = {}): HandEvent {
  return {
    v: 1,
    type: 'hand.pointer',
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
    send({ v: 1, type: 'hand.click', x: 0.5, y: 0.5 })
    expect(clicks).toBe(1)
    expect(document.activeElement).toBe(getByText('target'))
  })

  it('does nothing when no button is under the hand', () => {
    let clicks = 0
    const { getByText } = renderCursor(
      <button type="button" onClick={() => (clicks += 1)}>
        far
      </button>,
    )
    placeAt(getByText('far'), 0, 0)
    send({ v: 1, type: 'hand.click', x: 0.5, y: 0.5 })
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
