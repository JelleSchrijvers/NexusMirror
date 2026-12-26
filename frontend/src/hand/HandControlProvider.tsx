import type { ReactNode } from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSettings } from '../settings/settingsContext.ts'
import { PROTOCOL_VERSION } from '../types/tracking.ts'
import type { HandControlState, HandEvent, HandListener } from './handControlContext.ts'
import { HandControlContext, TRACKING_OFF } from './handControlContext.ts'
import type { TrackingConnection } from './trackingConnection.ts'
import { openTrackingConnection } from './trackingConnection.ts'

const OFF: HandControlState = { connection: 'off', tracking: TRACKING_OFF }
const CONNECTING: HandControlState = { connection: 'connecting', tracking: TRACKING_OFF }
const HIDDEN_POINTER: HandEvent = {
  v: PROTOCOL_VERSION,
  type: 'hand.pointer',
  visible: false,
  x: 0,
  y: 0,
  pinched: false,
}

export function HandControlProvider({ children }: { children: ReactNode }) {
  const { handControl, cameraIndex } = useSettings().settings
  const [live, setLive] = useState<HandControlState>(CONNECTING)
  const listenersRef = useRef(new Set<HandListener>())
  const connectionRef = useRef<TrackingConnection | null>(null)
  const cameraRef = useRef(cameraIndex)

  const publish = useCallback((event: HandEvent) => {
    listenersRef.current.forEach((listener) => listener(event))
  }, [])

  const subscribe = useCallback((listener: HandListener) => {
    listenersRef.current.add(listener)
    return () => {
      listenersRef.current.delete(listener)
    }
  }, [])

  // Declared before the connecting effect so the ref is current when it runs.
  useEffect(() => {
    cameraRef.current = cameraIndex
    connectionRef.current?.setCamera(cameraIndex)
  }, [cameraIndex])

  useEffect(() => {
    if (!handControl) {
      return
    }
    const connection = openTrackingConnection({
      camera: cameraRef.current,
      onConnection: (state) => {
        if (state === 'lost') {
          publish(HIDDEN_POINTER)
        }
        // The last known tracking status means nothing without a connection.
        setLive((current) => ({
          connection: state,
          tracking: state === 'connected' ? current.tracking : TRACKING_OFF,
        }))
      },
      onStatus: (tracking) => {
        if (tracking.state !== 'active') {
          publish(HIDDEN_POINTER)
        }
        setLive((current) => ({ ...current, tracking }))
      },
      onPointer: publish,
      onClick: publish,
    })
    connectionRef.current = connection
    return () => {
      connectionRef.current = null
      connection.close()
      publish(HIDDEN_POINTER)
      setLive(CONNECTING)
    }
  }, [handControl, publish])

  const state = handControl ? live : OFF
  const value = useMemo(
    () => ({ connection: state.connection, tracking: state.tracking, subscribe }),
    [state, subscribe],
  )

  return <HandControlContext value={value}>{children}</HandControlContext>
}
