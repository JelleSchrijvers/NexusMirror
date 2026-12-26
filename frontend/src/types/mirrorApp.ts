import type { ComponentType } from 'react'

interface MirrorAppBase {
  id: string
  name: string
  description: string
  version: string
  icon: ComponentType
}

export interface BuiltInApp extends MirrorAppBase {
  kind: 'builtin'
  component: ComponentType
}

// Not used yet: external links are added in a later milestone. Declared now so that code
// handling MirrorApp has to check `kind` from the start.
export interface LinkApp extends MirrorAppBase {
  kind: 'link'
  url: string
  display: 'embedded' | 'window'
}

export type MirrorApp = BuiltInApp | LinkApp
