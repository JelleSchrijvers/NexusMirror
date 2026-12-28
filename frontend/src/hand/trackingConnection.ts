import type {
  CalibrationAction,
  CalibrationMessage,
  ClientMessage,
  HandClickMessage,
  HandCount,
  HandPointerMessage,
  TrackingStatus,
} from '../types/tracking.ts'
import { parseServerMessage, PROTOCOL_VERSION } from '../types/tracking.ts'

export const RECONNECT_DELAYS_MS = [1000, 2000, 4000, 5000]

export interface SocketLike {
  onopen: (() => void) | null
  onmessage: ((event: { data: unknown }) => void) | null
  onclose: (() => void) | null
  send(data: string): void
  close(): void
}

export type SocketConstructor = new (url: string) => SocketLike

export interface Timers {
  setTimeout(callback: () => void, ms: number): unknown
  clearTimeout(id: unknown): void
}

export interface TrackingCallbacks {
  onConnection(connection: 'connecting' | 'connected' | 'lost'): void
  onStatus(status: TrackingStatus): void
  onPointer(message: HandPointerMessage): void
  onClick(message: HandClickMessage): void
  onCalibration(message: CalibrationMessage): void
}

export interface TrackingConnectionOptions extends TrackingCallbacks {
  camera: number
  hands: HandCount
  url?: string
  WebSocketImpl?: SocketConstructor
  timers?: Timers
}

export interface TrackingConnection {
  setSource(camera: number, hands: HandCount): void
  // Dropped while the socket is not open: a late command would surprise.
  calibrate(action: CalibrationAction): void
  close(): void
}

const browserTimers: Timers = {
  setTimeout: (callback, ms) => setTimeout(callback, ms),
  clearTimeout: (id) => clearTimeout(id as ReturnType<typeof setTimeout>),
}

export function trackingUrl(location: { protocol: string; host: string }): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/ws/tracking`
}

// Connects at once and keeps reconnecting until close(). Closing the socket
// also tells the backend that this page no longer needs the camera.
export function openTrackingConnection({
  camera,
  hands,
  url = trackingUrl(window.location),
  WebSocketImpl = WebSocket as unknown as SocketConstructor,
  timers = browserTimers,
  onConnection,
  onStatus,
  onPointer,
  onClick,
  onCalibration,
}: TrackingConnectionOptions): TrackingConnection {
  let wantedCamera = camera
  let wantedHands = hands
  let socket: SocketLike | null = null
  let open = false
  let closed = false
  let attempt = 0
  let timerId: unknown

  function send(message: ClientMessage): void {
    socket?.send(JSON.stringify(message))
  }

  function sendStart(): void {
    send({
      v: PROTOCOL_VERSION,
      type: 'tracking.start',
      camera: wantedCamera,
      hands: wantedHands,
    })
  }

  function connect(): void {
    const current = new WebSocketImpl(url)
    socket = current
    current.onopen = () => {
      open = true
      attempt = 0
      onConnection('connected')
      sendStart()
    }
    current.onmessage = ({ data }) => {
      const message = typeof data === 'string' ? parseServerMessage(data) : null
      if (message === null) {
        return
      }
      if (message.type === 'hand.pointer') {
        onPointer(message)
      } else if (message.type === 'hand.click') {
        onClick(message)
      } else if (message.type !== 'tracking.status') {
        onCalibration(message)
      } else {
        const { state, error, camera } = message
        onStatus({ state, error, camera })
      }
    }
    // A failed connection also ends here, so no onerror handler is needed.
    current.onclose = () => {
      open = false
      onConnection('lost')
      const last = RECONNECT_DELAYS_MS.length - 1
      timerId = timers.setTimeout(connect, RECONNECT_DELAYS_MS[Math.min(attempt, last)])
      attempt += 1
    }
  }

  onConnection('connecting')
  connect()

  return {
    setSource(nextCamera, nextHands) {
      if ((nextCamera === wantedCamera && nextHands === wantedHands) || closed) {
        return
      }
      wantedCamera = nextCamera
      wantedHands = nextHands
      if (open) {
        sendStart()
      }
    },
    calibrate(action) {
      if (open) {
        send({ v: PROTOCOL_VERSION, type: `calibration.${action}` })
      }
    },
    close() {
      closed = true
      open = false
      timers.clearTimeout(timerId)
      if (socket) {
        // Messages already on their way must not reach a caller that left.
        socket.onopen = socket.onmessage = socket.onclose = null
        socket.close()
        socket = null
      }
    },
  }
}
