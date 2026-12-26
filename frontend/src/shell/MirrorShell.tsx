import { useEffect, useReducer, useRef } from 'react'
import { PillButton } from '../components/PillButton/PillButton.tsx'
import type { MirrorApp } from '../types/mirrorApp.ts'
import { AppWindow } from './AppWindow.tsx'
import { Launcher } from './Launcher.tsx'
import styles from './MirrorShell.module.css'
import { initialView, navigationReducer } from './navigation.ts'
import { useEscapeKey } from './useEscapeKey.ts'

export function MirrorShell({ apps }: { apps: readonly MirrorApp[] }) {
  const [view, dispatch] = useReducer(navigationReducer, initialView)
  const zoneRef = useRef<HTMLDivElement>(null)
  const navRef = useRef<HTMLButtonElement>(null)
  const previousViewRef = useRef(view)

  const onMirror = view.name === 'mirror'
  const openApp =
    view.name === 'app' ? apps.find((app) => app.id === view.appId) : undefined

  useEscapeKey(!onMirror, () => dispatch({ type: 'back' }))

  // Focus follows navigation, never the first page load: until the first
  // action, `view` is still the object the ref started with.
  useEffect(() => {
    const previous = previousViewRef.current
    if (previous === view) {
      return
    }
    previousViewRef.current = view

    if (view.name === 'mirror') {
      navRef.current?.focus()
    } else if (view.name === 'app') {
      zoneRef.current?.querySelector('h2')?.focus()
    } else {
      const tiles = [
        ...(zoneRef.current?.querySelectorAll<HTMLElement>('[data-app-id]') ?? []),
      ]
      const left = previous.name === 'app' ? previous.appId : null
      const tile = tiles.find((candidate) => candidate.dataset.appId === left)
      ;(tile ?? tiles[0])?.focus()
    }
  }, [view])

  return (
    <>
      {!onMirror && (
        <div ref={zoneRef} className={styles.zone}>
          <div className={styles.composition}>
            {openApp ? (
              <AppWindow
                key={openApp.id}
                app={openApp}
                onBack={() => dispatch({ type: 'back' })}
              />
            ) : (
              <Launcher
                apps={apps}
                onOpen={(appId) => dispatch({ type: 'openApp', appId })}
              />
            )}
          </div>
        </div>
      )}
      <div className={styles.nav}>
        <PillButton
          ref={navRef}
          emphasis
          className={styles.navButton}
          onClick={() => dispatch({ type: onMirror ? 'openLauncher' : 'close' })}
        >
          {onMirror ? 'Apps' : 'Close'}
        </PillButton>
      </div>
    </>
  )
}
