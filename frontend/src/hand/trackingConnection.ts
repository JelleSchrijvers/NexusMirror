import type {
  ClientMessage,
  HandClickMessage,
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
}

export interface TrackingConnectionOptions extends TrackingCallbacks {
  camera: number
  url?: string
  WebSocketImpl?: SocketConstructor
  timers?: Timers
}

export interface TrackingConnection {
  setCamera(camera: number): void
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
  url = trackingUrl(window.location),
  WebSocketImpl = WebSocket as unknown as SocketConstructor,
  timers = browserTimers,
  onConnection,
  onStatus,
  onPointer,
  onClick,
}: TrackingConnectionOptions): TrackingConnection {
  let wantedCamera = camera
  let socket: SocketLike | null = null
  let open = false
  let closed = false
  let attempt = 0
  let timerId: unknown

  function sendStart(): void {
    const message: ClientMessage = {
      v: PROTOCOL_VERSION,
      type: 'tracking.start',
      camera: wantedCamera,
    }
    socket?.send(JSON.stringify(message))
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
    setCamera(next) {
      if (next === wantedCamera || closed) {
        return
      }
      wantedCamera = next
      if (open) {
        sendStart()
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
