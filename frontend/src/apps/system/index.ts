import type { MirrorApp } from '../../types/mirrorApp.ts'
import { SystemApp } from './SystemApp.tsx'
import { SystemIcon } from './SystemIcon.tsx'

export const systemApp: MirrorApp = {
  kind: 'builtin',
  id: 'system',
  name: 'System',
  description: 'Shows the connection to the backend.',
  version: '0.1.0',
  icon: SystemIcon,
  component: SystemApp,
}
