import type { MirrorApp } from '../../types/mirrorApp.ts'
import { SettingsApp } from './SettingsApp.tsx'
import { SettingsIcon } from './SettingsIcon.tsx'

export const settingsApp: MirrorApp = {
  kind: 'builtin',
  id: 'settings',
  name: 'Settings',
  description: 'Changes how the mirror looks.',
  version: '0.1.0',
  icon: SettingsIcon,
  component: SettingsApp,
}
