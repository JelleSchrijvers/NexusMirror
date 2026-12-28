import type { HandCount } from '../types/tracking.ts'
import { isCameraIndex } from '../types/tracking.ts'

export type TimeFormat = '24h' | '12h'

export interface Settings {
  timeFormat: TimeFormat
  showDayProgress: boolean
  handControl: boolean
  handCount: HandCount
  cameraIndex: number
}

export const DEFAULT_SETTINGS: Readonly<Settings> = {
  timeFormat: '24h',
  showDayProgress: true,
  handControl: false,
  handCount: 2,
  cameraIndex: 0,
}

export const SETTINGS_STORAGE_KEY = 'nexusmirror.settings'

// Stored text may be hand-edited or written by another version, so every field
// is checked on its own: one bad value must not reset the others.
export function parseSettings(raw: string | null): Settings {
  let value: unknown = null
  try {
    value = raw === null ? null : JSON.parse(raw)
  } catch {
    // Not JSON: fall through to the defaults.
  }
  const stored = (
    typeof value === 'object' && value !== null ? value : {}
  ) as Record<string, unknown>

  return {
    timeFormat:
      stored.timeFormat === '24h' || stored.timeFormat === '12h'
        ? stored.timeFormat
        : DEFAULT_SETTINGS.timeFormat,
    showDayProgress:
      typeof stored.showDayProgress === 'boolean'
        ? stored.showDayProgress
        : DEFAULT_SETTINGS.showDayProgress,
    handControl:
      typeof stored.handControl === 'boolean'
        ? stored.handControl
        : DEFAULT_SETTINGS.handControl,
    handCount:
      stored.handCount === 1 || stored.handCount === 2
        ? stored.handCount
        : DEFAULT_SETTINGS.handCount,
    cameraIndex: isCameraIndex(stored.cameraIndex)
      ? stored.cameraIndex
      : DEFAULT_SETTINGS.cameraIndex,
  }
}

export function loadSettings(): Settings {
  try {
    return parseSettings(localStorage.getItem(SETTINGS_STORAGE_KEY))
  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

export function saveSettings(settings: Settings): void {
  try {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings))
  } catch {
    // Storage blocked or full: the settings still apply until the page reloads.
  }
}
