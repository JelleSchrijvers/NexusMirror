export type View =
  | { name: 'mirror' }
  | { name: 'launcher' }
  | { name: 'app'; appId: string }

export type NavigationAction =
  | { type: 'openLauncher' }
  | { type: 'openApp'; appId: string }
  | { type: 'back' }
  | { type: 'close' }

export const initialView: View = { name: 'mirror' }

export function navigationReducer(view: View, action: NavigationAction): View {
  switch (action.type) {
    case 'openLauncher':
      return { name: 'launcher' }
    case 'openApp':
      return { name: 'app', appId: action.appId }
    // Returning the same object lets React skip the re-render.
    case 'back':
      if (view.name === 'mirror') {
        return view
      }
      return view.name === 'app' ? { name: 'launcher' } : initialView
    case 'close':
      return view.name === 'mirror' ? view : initialView
  }
}
