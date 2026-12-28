// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useEffect } from 'react'
import { SettingsProvider } from '../settings/SettingsProvider.tsx'
import { useSettings } from '../settings/settingsContext.ts'
import { HandControlProvider } from './HandControlProvider.tsx'
import type { HandEvent } from './handControlContext.ts'
import { useHandControl } from './handControlContext.ts'

class FakeSocket {
  static made: FakeSocket[] = []
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: (() => void) | null = null
  closed = false
  constructor() {
    FakeSocket.made.push(this)
  }
  sent: { type: string; hands?: number }[] = []
  send(data: string): void {
    this.sent.push(JSON.parse(data))
  }
  close(): void {
    this.closed = true
  }
}

const originalWebSocket = globalThis.WebSocket
let renders = 0
let received: HandEvent[] = []

function replaceWebSocket(value: unknown): void {
  Object.defineProperty(globalThis, 'WebSocket', {
    configurable: true,
    writable: true,
    value,
  })
}

function Probe() {
  const { connection, subscribe, calibration, startCalibration, cancelCalibration } =
    useHandControl()
  const { updateSettings } = useSettings()
  useEffect(() => subscribe((event) => received.push(event)), [subscribe])
  renders += 1
  return (
    <>
      <button type="button" onClick={() => updateSettings({ handControl: true })}>
        on
      </button>
      <button type="button" onClick={() => updateSettings({ handControl: false })}>
        off
      </button>
      <button type="button" onClick={startCalibration}>
        calibrate
      </button>
      <button type="button" onClick={cancelCalibration}>
        cancel
      </button>
      <button type="button" onClick={() => updateSettings({ handCount: 1 })}>
        one hand
      </button>
      <p>{connection}</p>
      <output>{JSON.stringify(calibration)}</output>
    </>
  )
}

describe('HandControlProvider', () => {
  beforeEach(() => {
    localStorage.clear()
    FakeSocket.made = []
    renders = 0
    received = []
    replaceWebSocket(FakeSocket)
  })

  afterEach(() => {
    cleanup()
    replaceWebSocket(originalWebSocket)
  })

  it('connects only while enabled and delivers pointers without rendering', () => {
    render(
      <SettingsProvider>
        <HandControlProvider>
          <Probe />
        </HandControlProvider>
      </SettingsProvider>,
    )
    expect(FakeSocket.made.length).toBe(0)
    expect(document.querySelector('p')?.textContent).toBe('off')

    fireEvent.click(screen.getByText('on'))
    expect(FakeSocket.made.length).toBe(1)
    act(() => FakeSocket.made[0].onopen?.())
    expect(document.querySelector('p')?.textContent).toBe('connected')

    const before = renders
    act(() =>
      FakeSocket.made[0].onmessage?.({
        data: '{"v":2,"type":"hand.pointer","hand":"left","visible":true,"x":0.5,"y":0.5,"pinched":false}',
      }),
    )
    expect(renders).toBe(before)
    expect(received.length).toBe(1)

    fireEvent.click(screen.getByText('off'))
    expect(FakeSocket.made[0].closed).toBe(true)
    expect(document.querySelector('p')?.textContent).toBe('off')
    const last = received.at(-1)
    expect(last?.type === 'hand.pointer' && last.visible).toBe(false)
  })

  it('hides the pointer when tracking stops or the connection drops', () => {
    render(
      <SettingsProvider>
        <HandControlProvider>
          <Probe />
        </HandControlProvider>
      </SettingsProvider>,
    )
    fireEvent.click(screen.getByText('on'))
    const socket = FakeSocket.made[0]
    act(() => socket.onopen?.())
    const show = () =>
      act(() =>
        socket.onmessage?.({
          data: '{"v":2,"type":"hand.pointer","hand":"left","visible":true,"x":0.5,"y":0.5,"pinched":false}',
        }),
      )
    const lastVisible = () => {
      const last = received.at(-1)
      return last?.type === 'hand.pointer' ? last.visible : null
    }

    show()
    expect(lastVisible()).toBe(true)
    act(() =>
      socket.onmessage?.({
        data: '{"v":2,"type":"tracking.status","state":"error","error":"camera_lost","camera":0}',
      }),
    )
    expect(lastVisible()).toBe(false)

    show()
    expect(lastVisible()).toBe(true)
    act(() => socket.onclose?.())
    expect(lastVisible()).toBe(false)
  })

  it('follows a calibration run and forgets it when tracking goes away', () => {
    render(
      <SettingsProvider>
        <HandControlProvider>
          <Probe />
        </HandControlProvider>
      </SettingsProvider>,
    )
    fireEvent.click(screen.getByText('on'))
    const socket = FakeSocket.made[0]
    act(() => socket.onopen?.())
    const receive = (message: object) =>
      act(() => socket.onmessage?.({ data: JSON.stringify({ v: 2, ...message }) }))
    const state = () => JSON.parse(document.querySelector('output')?.textContent ?? '')
    const status = (value: string) =>
      receive({ type: 'tracking.status', state: value, error: null, camera: 0 })
    const progress = {
      type: 'calibration.progress',
      step: 'hands',
      hand: null,
      index: 0,
      total: 1,
      progress: 0,
      target: null,
      hint: null,
      left_seen: false,
      right_seen: false,
    }

    fireEvent.click(screen.getByText('calibrate'))
    expect(state().active).toBe(false)
    status('active')
    receive({ type: 'calibration.info', calibrated_at: null, summary: null })
    expect(state().info).toEqual({ calibrated_at: null, summary: null })
    fireEvent.click(screen.getByText('calibrate'))
    expect(socket.sent.at(-1)?.type).toBe('calibration.start')
    receive(progress)
    expect(state().progress.step).toBe('hands')

    fireEvent.click(screen.getByText('cancel'))
    expect(socket.sent.at(-1)?.type).toBe('calibration.cancel')
    receive({ type: 'calibration.ended', reason: 'cancelled' })
    receive(progress)
    expect(state()).toMatchObject({ active: false, progress: null, lastEnded: 'cancelled' })

    fireEvent.click(screen.getByText('calibrate'))
    status('off')
    expect(state()).toEqual({ active: false, progress: null, info: null, lastEnded: 'failed' })

    fireEvent.click(screen.getByText('one hand'))
    expect(socket.sent.at(-1)).toMatchObject({ type: 'tracking.start', hands: 1 })

    // A lost connection ends the run too: no progress or end will arrive any more.
    status('active')
    fireEvent.click(screen.getByText('calibrate'))
    receive(progress)
    act(() => socket.onclose?.())
    expect(state()).toEqual({ active: false, progress: null, info: null, lastEnded: 'failed' })
  })
})
