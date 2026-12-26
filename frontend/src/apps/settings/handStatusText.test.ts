import { describe, expect, it } from 'vitest'
import type { TrackingStatus } from '../../types/tracking.ts'
import { handStatusText } from './handStatusText.ts'

const idle: TrackingStatus = { state: 'off', error: null, camera: null }

describe('handStatusText', () => {
  it('reports nothing while hand control is off', () => {
    expect(handStatusText('off', idle)).toBeNull()
  })

  it('reports the connection before the camera', () => {
    expect(handStatusText('connecting', idle)).toBe('Connecting…')
    expect(handStatusText('lost', idle)).toBe('No connection to the backend')
  })

  it('waits for the camera while tracking has not started', () => {
    expect(handStatusText('connected', idle)).toBe('Starting camera…')
    expect(
      handStatusText('connected', { state: 'starting', error: null, camera: 1 }),
    ).toBe('Starting camera…')
  })

  it('asks for an open hand once tracking is active', () => {
    expect(handStatusText('connected', { state: 'active', error: null, camera: 0 })).toBe(
      'Show your open hand',
    )
  })

  it('explains each tracking error', () => {
    const error = (kind: TrackingStatus['error']) =>
      handStatusText('connected', { state: 'error', error: kind, camera: 0 })
    expect(error('camera_unavailable')).toBe(
      'Camera not available: choose another one or close apps that use it',
    )
    expect(error('camera_lost')).toBe('Camera stopped')
    expect(error('model_missing')).toBe('Hand model missing: see README')
    expect(error('tracking_failed')).toBe('Hand tracking stopped working')
    expect(error(null)).toBe('Hand tracking stopped working')
  })
})
