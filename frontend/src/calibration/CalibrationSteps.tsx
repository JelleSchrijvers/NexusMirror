import { useEffect, useEffectEvent, useState } from 'react'
import type {
  CalibrationEndReason,
  CalibrationProgressMessage,
  Side,
} from '../types/tracking.ts'
import { ActionButton, Frame } from './CalibrationFrame.tsx'
import { HandSkeleton } from './HandSkeleton.tsx'
import { advanceReach, reachSpotIndex, REACH_SPOTS } from './reach.ts'
import type { ReachHistory } from './reach.ts'
import {
  endedText,
  headingFor,
  hintText,
  pinchCountText,
  reachCountText,
  seenText,
  sideName,
  stepLabel,
  subtitleFor,
} from './calibrationText.ts'
import styles from './CalibrationSteps.module.css'

// Saved is only a confirmation; the failures need a moment to be read.
const SAVED_MS = 1500
const FAILED_MS = 8000

export function WaitingStep({ onCancel }: { onCancel: () => void }) {
  return (
    <Frame
      title="Starting…"
      controls={<ActionButton onClick={onCancel}>Cancel</ActionButton>}
    />
  )
}

export function HandsStep({
  progress,
  handCount,
  onCancel,
}: {
  progress: CalibrationProgressMessage
  handCount: 1 | 2
  onCancel: () => void
}) {
  const seen: Record<Side, boolean> = {
    left: progress.left_seen,
    right: progress.right_seen,
  }
  // With one hand, show the hand the backend measures, else whichever one is up.
  const sides: Side[] =
    handCount === 1
      ? [progress.hand ?? (progress.right_seen && !progress.left_seen ? 'right' : 'left')]
      : ['left', 'right']

  return (
    <Frame
      label={stepLabel('hands')}
      title={headingFor('hands', { handCount, total: progress.total })}
      subtitle={subtitleFor('hands')}
      stage={
        <>
          <div className={styles.hands}>
            {sides.map((side) => (
              <div key={side} className={styles.handColumn}>
                <HandSkeleton side={side} width={handCount === 1 ? 300 : 380} dim={!seen[side]} />
                <p className={styles.caption}>{seenText(side, seen[side])}</p>
              </div>
            ))}
          </div>
          <div
            className={styles.bar}
            role="progressbar"
            aria-label="Hands seen"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(progress.progress * 100)}
          >
            <div className={styles.barFill} style={{ width: `${progress.progress * 100}%` }} />
          </div>
          <p className={styles.hint} aria-live="polite">
            {hintText('hands', progress.hint)}
          </p>
        </>
      }
      controls={<ActionButton onClick={onCancel}>Cancel</ActionButton>}
    />
  )
}

export function ReachStep({
  progress,
  onCancel,
}: {
  progress: CalibrationProgressMessage
  onCancel: () => void
}) {
  const hand = progress.hand ?? 'left'
  const active = reachSpotIndex(progress.target)
  // Done dots are remembered here, because the backend only says how many are done.
  const [stored, setStored] = useState<ReachHistory | null>(null)
  const history = advanceReach(stored, progress.index, active)
  if (history !== stored) {
    setStored(history)
  }

  return (
    <>
      <Frame
        label={stepLabel('reach')}
        title={headingFor('reach', { handCount: 2, total: progress.total })}
        subtitle={subtitleFor('reach')}
        corners
        stage={
          <>
            <HandSkeleton side={hand} width={380} />
            <p className={styles.caption}>{reachCountText(progress.index, progress.total)}</p>
            <p className={styles.hint} aria-live="polite">
              {hintText('reach', progress.hint)}
            </p>
          </>
        }
        controls={<ActionButton onClick={onCancel}>Cancel</ActionButton>}
      />
      <div className={styles.field} aria-hidden="true">
        {REACH_SPOTS.map((spot, index) => {
          const state =
            index === active ? 'active' : history.done.includes(index) ? 'done' : 'pending'
          return (
            <div
              key={index}
              className={styles.spot}
              data-state={state}
              style={{ left: `${spot.x * 100}%`, top: `${spot.y * 100}%` }}
            >
              {state === 'active' && (
                <svg className={styles.ring} viewBox="0 0 144 144">
                  <circle className={styles.ringTrack} cx={72} cy={72} r={62} />
                  <circle
                    className={styles.ringArc}
                    cx={72}
                    cy={72}
                    r={62}
                    pathLength={1}
                    strokeDasharray={`${progress.progress} 1`}
                    transform="rotate(-90 72 72)"
                  />
                </svg>
              )}
            </div>
          )
        })}
      </div>
    </>
  )
}

export function PinchStep({
  progress,
  onCancel,
}: {
  progress: CalibrationProgressMessage
  onCancel: () => void
}) {
  const hand = progress.hand ?? 'right'
  return (
    <Frame
      label={stepLabel('pinch')}
      title={headingFor('pinch', { handCount: 2, total: progress.total })}
      subtitle={subtitleFor('pinch')}
      stage={
        <>
          <HandSkeleton side={hand} pose="pinch" width={420} />
          <p className={styles.caption}>{`${sideName(hand)} hand`}</p>
          <div className={styles.pinchDots} role="img" aria-label={pinchCountText(progress.index, progress.total)}>
            {Array.from({ length: progress.total }, (_, index) => (
              <span
                key={index}
                className={styles.pinchDot}
                data-filled={index < progress.index || undefined}
              />
            ))}
          </div>
          <p className={styles.count}>{pinchCountText(progress.index, progress.total)}</p>
          <p className={styles.hint} aria-live="polite">
            {hintText('pinch', progress.hint)}
          </p>
        </>
      }
      controls={<ActionButton onClick={onCancel}>Cancel</ActionButton>}
    />
  )
}

export function EndedStep({
  reason,
  saving = false,
  onClose,
}: {
  saving?: boolean
  reason: Exclude<CalibrationEndReason, 'cancelled'>
  onClose: () => void
}) {
  const closeLater = useEffectEvent(() => onClose())
  useEffect(() => {
    const timer = window.setTimeout(
      () => closeLater(),
      reason === 'saved' ? SAVED_MS : FAILED_MS,
    )
    return () => window.clearTimeout(timer)
  }, [reason])

  return (
    <Frame
      title={endedText(reason, saving)}
      controls={
        reason === 'saved' ? undefined : <ActionButton onClick={onClose}>Close</ActionButton>
      }
    />
  )
}
