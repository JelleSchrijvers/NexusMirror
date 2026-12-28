import type { ReactNode } from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSettings } from '../settings/settingsContext.ts'
import type { CalibrationMessage, Side } from '../types/tracking.ts'
import { PROTOCOL_VERSION, SIDES } from '../types/tracking.ts'
import type {
  CalibrationState,
  HandControlState,
  HandEvent,
  HandListener,
} from './handControlContext.ts'
import {
  HandControlContext,
  NO_CALIBRATION,
  TRACKING_OFF,
} from './handControlContext.ts'
import type { TrackingConnection } from './trackingConnection.ts'
import { openTrackingConnection } from './trackingConnection.ts'

const OFF: HandControlState = { connection: 'off', tracking: TRACKING_OFF }
const CONNECTING: HandControlState = { connection: 'connecting', tracking: TRACKING_OFF }
function hiddenPointer(hand: Side): HandEvent {
  return {
    v: PROTOCOL_VERSION,
    type: 'hand.pointer',
    hand,
    visible: false,
    x: 0,
    y: 0,
    pinched: false,
  }
}

function applyCalibration(
  state: CalibrationState,
  message: CalibrationMessage,
): CalibrationState {
  switch (message.type) {
    case 'calibration.info': {
      const { calibrated_at, summary } = message
      return { ...state, info: { calibrated_at, summary } }
    }
    case 'calibration.progress':
      // One still on its way after the run ended must not reopen it.
      return state.active ? { ...state, progress: message } : state
    case 'calibration.ended':
      return { ...state, active: false, progress: null, lastEnded: message.reason }
  }
}

// Without active tracking there is no run, and the saved values are unknown.
function withoutTracking(state: CalibrationState): CalibrationState {
  return {
    active: false,
    progress: null,
    info: null,
    lastEnded: state.active ? 'failed' : state.lastEnded,
  }
}

export function HandControlProvider({ children }: { children: ReactNode }) {
  const { handControl, cameraIndex, handCount } = useSettings().settings
  const [live, setLive] = useState<HandControlState>(CONNECTING)
  const listenersRef = useRef(new Set<HandListener>())
  const connectionRef = useRef<TrackingConnection | null>(null)
  const sourceRef = useRef({ camera: cameraIndex, hands: handCount })
  const [calibration, setCalibration] = useState<CalibrationState>(NO_CALIBRATION)

  const publish = useCallback((event: HandEvent) => {
    listenersRef.current.forEach((listener) => listener(event))
  }, [])

  const hidePointers = useCallback(() => {
    SIDES.forEach((side) => publish(hiddenPointer(side)))
  }, [publish])

  const subscribe = useCallback((listener: HandListener) => {
    listenersRef.current.add(listener)
    return () => {
      listenersRef.current.delete(listener)
    }
  }, [])

  // Declared before the connecting effect so the ref is current when it runs.
  useEffect(() => {
    sourceRef.current = { camera: cameraIndex, hands: handCount }
    connectionRef.current?.setSource(cameraIndex, handCount)
  }, [cameraIndex, handCount])

  useEffect(() => {
    if (!handControl) {
      return
    }
    const connection = openTrackingConnection({
      ...sourceRef.current,
      onConnection: (state) => {
        if (state === 'lost') {
          hidePointers()
          setCalibration(withoutTracking)
        }
        // The last known tracking status means nothing without a connection.
        setLive((current) => ({
          connection: state,
          tracking: state === 'connected' ? current.tracking : TRACKING_OFF,
        }))
      },
      onStatus: (tracking) => {
        if (tracking.state !== 'active') {
          hidePointers()
          setCalibration(withoutTracking)
        }
        setLive((current) => ({ ...current, tracking }))
      },
      onPointer: publish,
      onClick: publish,
      onCalibration: (message) =>
        setCalibration((current) => applyCalibration(current, message)),
    })
    connectionRef.current = connection
    return () => {
      connectionRef.current = null
      connection.close()
      hidePointers()
      setLive(CONNECTING)
      setCalibration(NO_CALIBRATION)
    }
  }, [handControl, publish, hidePointers])

  const state = handControl ? live : OFF
  const tracking = state.tracking.state === 'active'

  const startCalibration = useCallback(() => {
    if (!tracking) {
      return
    }
    setCalibration((current) => ({
      ...current,
      active: true,
      progress: null,
      lastEnded: null,
    }))
    connectionRef.current?.calibrate('start')
  }, [tracking])

  const redoCalibration = useCallback(() => {
    setCalibration((current) => ({ ...current, progress: null }))
    connectionRef.current?.calibrate('redo')
  }, [])
  const saveCalibration = useCallback(() => {
    connectionRef.current?.calibrate('save')
  }, [])
  // The run is over when the backend says so, which it always does.
  const cancelCalibration = useCallback(() => {
    connectionRef.current?.calibrate('cancel')
  }, [])

  const value = useMemo(
    () => ({
      connection: state.connection,
      tracking: state.tracking,
      subscribe,
      calibration,
      startCalibration,
      redoCalibration,
      saveCalibration,
      cancelCalibration,
    }),
    [
      state,
      subscribe,
      calibration,
      startCalibration,
      redoCalibration,
      saveCalibration,
      cancelCalibration,
    ],
  )

  return <HandControlContext value={value}>{children}</HandControlContext>
}
