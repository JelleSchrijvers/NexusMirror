import type { MirrorApp } from '../../types/mirrorApp.ts'
import { CalendarApp } from './CalendarApp.tsx'
import { CalendarIcon } from './CalendarIcon.tsx'

export const calendarApp: MirrorApp = {
  kind: 'builtin',
  id: 'calendar',
  name: 'Calendar',
  description: 'Shows the current month.',
  version: '0.1.0',
  icon: CalendarIcon,
  component: CalendarApp,
}
