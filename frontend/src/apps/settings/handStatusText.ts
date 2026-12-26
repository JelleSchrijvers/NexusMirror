import type { HandConnection } from '../../hand/handControlContext.ts'
import type { TrackingStatus } from '../../types/tracking.ts'

// Null while hand control is off: there is nothing to report then.
export function handStatusText(
  connection: HandConnection,
  tracking: TrackingStatus,
): string | null {
  switch (connection) {
    case 'off':
      return null
    case 'connecting':
      return 'Connecting…'
    case 'lost':
      return 'No connection to the backend'
    case 'connected':
      break
  }
  switch (tracking.state) {
    case 'active':
      return 'Show your open hand'
    case 'error':
      return errorText(tracking.error)
    case 'off':
    case 'starting':
      return 'Starting camera…'
  }
}

function errorText(error: TrackingStatus['error']): string {
  switch (error) {
    case 'camera_unavailable':
      return 'Camera not available: choose another one or close apps that use it'
    case 'camera_lost':
      return 'Camera stopped'
    case 'model_missing':
      return 'Hand model missing: see README'
    case 'tracking_failed':
    case null:
      return 'Hand tracking stopped working'
  }
}
