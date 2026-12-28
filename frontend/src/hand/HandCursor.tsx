import { useEffect, useRef } from 'react'
import type { Side } from '../types/tracking.ts'
import { SIDES } from '../types/tracking.ts'
import type { HandEvent } from './handControlContext.ts'
import { useHandControl } from './handControlContext.ts'
import { DOUBLE_CLICK_MS, findTarget } from './targeting.ts'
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

interface Cursor {
  ring: HTMLDivElement | null
  target: HTMLElement | null
  // The first appearance jumps into place; later moves glide.
  shown: boolean
}

const newCursor = (): Cursor => ({ ring: null, target: null, shown: false })

export function HandCursor() {
  const { subscribe } = useHandControl()
  const cursorsRef = useRef<Record<Side, Cursor>>({
    left: newCursor(),
    right: newCursor(),
  })

  useEffect(() => {
    const cursors = cursorsRef.current
    let lastClick: { target: HTMLElement | null; at: number } = { target: null, at: 0 }

    const setTarget = (cursor: Cursor, next: HTMLElement | null) => {
      const previous = cursor.target
      if (previous === next) {
        return
      }
      cursor.target = next
      // The other hand may still point at the button this one just left.
      const other = SIDES.find((side) => cursors[side].target === previous)
      if (other) {
        previous?.setAttribute('data-hand-target', other)
      } else {
        previous?.removeAttribute('data-hand-target')
      }
      const side = SIDES.find((known) => cursors[known] === cursor)
      next?.setAttribute('data-hand-target', side ?? '')
    }

    const hide = (cursor: Cursor) => {
      if (cursor.ring) {
        cursor.ring.hidden = true
        delete cursor.ring.dataset.pinched
      }
      cursor.shown = false
      setTarget(cursor, null)
    }

    const onEvent = (event: HandEvent) => {
      const cursor = cursors[event.hand]
      const ring = cursor.ring
      if (!ring) {
        return
      }
      if (event.type === 'hand.click') {
        // Looked up now, not when the pointer last moved: the page may have changed.
        const { clientX, clientY } = toClient(event.x, event.y)
        const target = findTarget(document.body, clientX, clientY, snapPixels(ring))
        const at = performance.now()
        const repeated = target === lastClick.target && at - lastClick.at < DOUBLE_CLICK_MS
        if (target && !repeated) {
          lastClick = { target, at }
          target.focus()
          target.click()
        }
        return
      }
      if (!event.visible) {
        hide(cursor)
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
      if (cursor.shown) {
        ring.style.transform = transform
      } else {
        // Without this the ring would slide in from the top-left corner.
        ring.style.transition = 'none'
        ring.style.transform = transform
        ring.getBoundingClientRect()
        ring.style.transition = ''
        cursor.shown = true
      }
      setTarget(cursor, findTarget(document.body, clientX, clientY, snapPixels(ring)))
    }

    const unsubscribe = subscribe(onEvent)
    return () => {
      unsubscribe()
      SIDES.forEach((side) => hide(cursors[side]))
    }
  }, [subscribe])

  return SIDES.map((side) => (
    <div
      key={side}
      ref={(element) => {
        cursorsRef.current[side].ring = element
      }}
      className={styles.cursor}
      data-hand={side}
      aria-hidden="true"
      hidden
    >
      <span className={styles.ring} />
    </div>
  ))
}
