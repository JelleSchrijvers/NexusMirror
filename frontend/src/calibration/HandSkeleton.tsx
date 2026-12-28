import type { Side } from '../types/tracking.ts'
import { HAND_EDGES, OPEN_HAND, PINCH_HAND } from './handPose.ts'
import styles from './HandSkeleton.module.css'

// The left hand is drawn mirrored, as the user sees their own hand in the mirror.
// The grid's y starts 4 below the viewBox top; that keeps the fingertips inside it.
const TOP = 4

export function HandSkeleton({
  side,
  pose = 'open',
  width,
  dim = false,
}: {
  side: Side
  pose?: 'open' | 'pinch'
  // In design units.
  width: number
  dim?: boolean
}) {
  const landmarks = pose === 'pinch' ? PINCH_HAND : OPEN_HAND
  const mirror = side === 'left' ? (x: number) => 100 - x : (x: number) => x
  const colour = side === 'left' ? 'var(--color-hand-left)' : 'var(--color-hand-right)'

  return (
    <svg
      aria-hidden="true"
      viewBox="-4 0 108 112"
      className={styles.hand}
      data-dim={dim || undefined}
      style={{
        width: `calc(${width} * var(--visual-scale, 1) * var(--u))`,
        height: `calc(${width * 1.12} * var(--visual-scale, 1) * var(--u))`,
      }}
    >
      <g stroke={colour} strokeWidth={1.6} strokeLinecap="round">
        {HAND_EDGES.map(([from, to]) => (
          <line
            key={`${from}-${to}`}
            x1={mirror(landmarks[from][0])}
            y1={landmarks[from][1] + TOP}
            x2={mirror(landmarks[to][0])}
            y2={landmarks[to][1] + TOP}
          />
        ))}
      </g>
      <g fill="var(--color-text)">
        {landmarks.map(([x, y], index) => (
          <circle key={index} cx={mirror(x)} cy={y + TOP} r={2.2} />
        ))}
      </g>
    </svg>
  )
}
