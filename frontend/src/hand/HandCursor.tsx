import { useEffect, useRef } from 'react'
import type { HandEvent } from './handControlContext.ts'
import { useHandControl } from './handControlContext.ts'
import { findTarget } from './targeting.ts'
import styles from './HandCursor.module.css'

// Matches the ring's CSS size of 64 units; the snap distance is 48 of those.
const RING_UNITS = 64
const SNAP_UNITS = 48

// Pointer and click positions are fractions of the window, origin top-left.
function toClient(x: number, y: number): { clientX: number; clientY: number } {
  return { clientX: x * window.innerWidth, clientY: y * window.innerHeight }
}

function snapPixels(ring: HTMLElement): number {
  return (ring.getBoundingClientRect().width / RING_UNITS) * SNAP_UNITS
}

export function HandCursor() {
  const { subscribe } = useHandControl()
  const ringRef = useRef<HTMLDivElement>(null)
  const targetRef = useRef<HTMLElement | null>(null)
  // The first appearance jumps into place; later moves glide.
  const shownRef = useRef(false)

  useEffect(() => {
    const setTarget = (next: HTMLElement | null) => {
      if (targetRef.current === next) {
        return
      }
      targetRef.current?.removeAttribute('data-hand-target')
      next?.setAttribute('data-hand-target', '')
      targetRef.current = next
    }

    const hide = () => {
      const ring = ringRef.current
      if (ring) {
        ring.hidden = true
        delete ring.dataset.pinched
      }
      shownRef.current = false
      setTarget(null)
    }

    const onEvent = (event: HandEvent) => {
      const ring = ringRef.current
      if (!ring) {
        return
      }
      if (event.type === 'hand.click') {
        // Looked up now, not when the pointer last moved: the page may have changed.
        const { clientX, clientY } = toClient(event.x, event.y)
        const target = findTarget(document.body, clientX, clientY, snapPixels(ring))
        if (target) {
          target.focus()
          target.click()
        }
        return
      }
      if (!event.visible) {
        hide()
        return
      }

      const { clientX, clientY } = toClient(event.x, event.y)
      ring.hidden = false
      if (event.pinched) {
        ring.dataset.pinched = ''
      } else {
        delete ring.dataset.pinched
      }
      const transform = `translate(${clientX}px, ${clientY}px) translate(-50%, -50%)`
      if (shownRef.current) {
        ring.style.transform = transform
      } else {
        // Without this the ring would slide in from the top-left corner.
        ring.style.transition = 'none'
        ring.style.transform = transform
        ring.getBoundingClientRect()
        ring.style.transition = ''
        shownRef.current = true
      }
      setTarget(findTarget(document.body, clientX, clientY, snapPixels(ring)))
    }

    const unsubscribe = subscribe(onEvent)
    return () => {
      unsubscribe()
      hide()
    }
  }, [subscribe])

  return (
    <div
      ref={ringRef}
      className={styles.cursor}
      aria-hidden="true"
      hidden
    >
      <span className={styles.ring} />
    </div>
  )
}
