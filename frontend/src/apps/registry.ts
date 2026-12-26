import type { MirrorApp } from '../types/mirrorApp.ts'
import { calendarApp } from './calendar/index.ts'
import { settingsApp } from './settings/index.ts'
import { systemApp } from './system/index.ts'

// The only place to register an app. The order is the order in the launcher.
export const mirrorApps: readonly MirrorApp[] = [calendarApp, systemApp, settingsApp]
