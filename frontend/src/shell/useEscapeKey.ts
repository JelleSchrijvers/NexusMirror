import { useEffect, useEffectEvent } from 'react'

// Listens only while `active`. An app that handles Escape in a React `onKeyDown`
// calls preventDefault() there to keep the shell from also acting on it. A listener
// on `window` would run after this one, too late to stop it.
export function useEscapeKey(active: boolean, onEscape: () => void): void {
  const handleEscape = useEffectEvent(onEscape)

  useEffect(() => {
    if (!active) {
      return
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !event.defaultPrevented) {
        handleEscape()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [active])
}
