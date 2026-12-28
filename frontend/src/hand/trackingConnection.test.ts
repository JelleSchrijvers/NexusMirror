import { describe, expect, it } from 'vitest'
import type { SocketLike, Timers } from './trackingConnection.ts'
import { openTrackingConnection, trackingUrl } from './trackingConnection.ts'

class FakeSocket implements SocketLike {
  onopen: (() => void) | null = null
  onmessage: ((event: { data: unknown }) => void) | null = null
  onclose: (() => void) | null = null
  sent: unknown[] = []
  closed = false
  send(data: string): void {
    this.sent.push(JSON.parse(data))
  }
  close(): void {
    this.closed = true
  }
}

function setup() {
  const sockets: FakeSocket[] = []
  const pending: { callback: () => void; ms: number }[] = []
  const delays: number[] = []
  const events: unknown[] = []
  const timers: Timers = {
    setTimeout(callback, ms) {
      delays.push(ms)
      const timer = { callback, ms }
      pending.push(timer)
      return timer
    },
    clearTimeout(id) {
      const index = pending.indexOf(id as (typeof pending)[number])
      if (index >= 0) {
        pending.splice(index, 1)
      }
    },
  }
  const connection = openTrackingConnection({
    camera: 1,
    hands: 2,
    url: 'ws://test/ws/tracking',
    WebSocketImpl: class extends FakeSocket {
      constructor() {
        super()
        sockets.push(this)
      }
    },
    timers,
    onConnection: (state) => events.push(state),
    onStatus: (status) => events.push(status),
    onPointer: (message) => events.push(message.type),
    onClick: (message) => events.push(message.type),
    onCalibration: (message) => events.push(message.type),
  })
  const runTimer = () => pending.shift()?.callback()
  return { connection, sockets, pending, delays, events, runTimer }
}

const start = (camera: number, hands = 2) => ({
  v: 2,
  type: 'tracking.start',
  camera,
  hands,
})

describe('openTrackingConnection', () => {
  it('builds the URL from the page address', () => {
    expect(trackingUrl({ protocol: 'http:', host: 'localhost:5173' })).toBe(
      'ws://localhost:5173/ws/tracking',
    )
    expect(trackingUrl({ protocol: 'https:', host: 'mirror' })).toBe(
      'wss://mirror/ws/tracking',
    )
  })

  it('asks for tracking once the socket is open', () => {
    const { sockets, events } = setup()
    expect(sockets[0].sent).toEqual([])
    sockets[0].onopen?.()
    expect(sockets[0].sent).toEqual([start(1)])
    expect(events).toEqual(['connecting', 'connected'])
  })

  it('passes valid messages to their callback and ignores the rest', () => {
    const { sockets, events } = setup()
    const receive = (data: unknown) => sockets[0].onmessage?.({ data })
    receive('{"v":2,"type":"tracking.status","state":"off","error":null,"camera":null}')
    receive('{"v":2,"type":"hand.pointer","hand":"left","visible":false,"x":0,"y":0,"pinched":false}')
    receive('{"v":2,"type":"hand.click","hand":"right","x":0,"y":0}')
    receive('{"v":2,"type":"calibration.ended","reason":"failed"}')
    receive('garbage')
    receive(new ArrayBuffer(1))
    expect(events).toEqual([
      'connecting',
      { state: 'off', error: null, camera: null },
      'hand.pointer',
      'hand.click',
      'calibration.ended',
    ])
  })

  it('reconnects with a growing delay that resets after success', () => {
    const { sockets, delays, events, runTimer } = setup()
    for (let index = 0; index < 5; index += 1) {
      sockets[index].onclose?.()
      runTimer()
    }
    expect(delays).toEqual([1000, 2000, 4000, 5000, 5000])
    expect(events[1]).toBe('lost')

    sockets[5].onopen?.()
    expect(sockets[5].sent).toEqual([start(1)])
    sockets[5].onclose?.()
    expect(delays[5]).toBe(1000)
  })

  it('sends a new start when the camera or the hand count changes', () => {
    const { connection, sockets, runTimer } = setup()
    sockets[0].onopen?.()
    connection.setSource(1, 2)
    connection.setSource(3, 2)
    connection.setSource(3, 1)
    expect(sockets[0].sent).toEqual([start(1), start(3), start(3, 1)])

    sockets[0].onclose?.()
    connection.setSource(4, 1)
    runTimer()
    sockets[1].onopen?.()
    expect(sockets[1].sent).toEqual([start(4, 1)])
  })

  it('sends calibration commands only while the socket is open', () => {
    const { connection, sockets } = setup()
    connection.calibrate('start')
    sockets[0].onopen?.()
    connection.calibrate('save')
    expect(sockets[0].sent).toEqual([start(1), { v: 2, type: 'calibration.save' }])
  })

  it('does not reconnect or report anything after close()', () => {
    const { connection, sockets, pending, events } = setup()
    sockets[0].onopen?.()
    connection.close()
    expect(sockets[0].closed).toBe(true)
    expect(sockets[0].onclose).toBe(null)
    expect(sockets[0].onmessage).toBe(null)
    expect(pending).toEqual([])
    expect(events).toEqual(['connecting', 'connected'])
  })

  it('cancels a waiting reconnect on close()', () => {
    const { connection, sockets, pending } = setup()
    sockets[0].onclose?.()
    expect(pending.length).toBe(1)
    connection.close()
    expect(pending).toEqual([])
    expect(sockets.length).toBe(1)
  })
})
