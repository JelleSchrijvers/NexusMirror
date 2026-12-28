import { useEffect, useRef, useState } from 'react'
import { useHandControl } from '../hand/handControlContext.ts'
import { DOUBLE_CLICK_MS, findTarget } from '../hand/targeting.ts'
import { ActionButton, Frame } from './CalibrationFrame.tsx'
import {
  checkCountText,
  headingFor,
  resultCountText,
  resultHeading,
  stepLabel,
  subtitleFor,
  summaryRows,
} from './calibrationText.ts'
import { advanceCheck, CHECK_SPOTS, isCheckFinished, isReady, START_CHECK } from './check.ts'
import type { CheckState } from './check.ts'
import styles from './CheckStep.module.css'

// The hand cursor snaps to a button within 48 units, and a test spot is 150 wide.
// Using the same reach here keeps "a hand click that missed" in step with the cursor.
const SNAP_UNITS = 48
const SPOT_UNITS = 150

export function CheckStep({ onSave }: { onSave: () => void }) {
  const {
    subscribe,
    calibration,
    cancelCalibration,
    redoCalibration,
    saveCalibration,
  } = useHandControl()
  const [check, setCheck] = useState<CheckState>(START_CHECK)
  const spotRef = useRef<HTMLButtonElement>(null)
  const finished = isCheckFinished(check)
  // The last button hit, to recognise the other hand pinching along with it.
  const lastHitRef = useRef<{ x: number; y: number; at: number } | null>(null)

  useEffect(
    () =>
      subscribe((event) => {
        if (event.type !== 'hand.click') {
          return
        }
        // A click that lands on the spot is counted by its onClick, not here.
        const spot = spotRef.current
        if (!spot) {
          return
        }
        const snap = (spot.getBoundingClientRect().width / SPOT_UNITS) * SNAP_UNITS
        const target = findTarget(
          document.body,
          event.x * window.innerWidth,
          event.y * window.innerHeight,
          snap,
        )
        // The other hand pinching along with a hit is not a miss on the next button.
        const hit = lastHitRef.current
        const alongside =
          hit !== null &&
          performance.now() - hit.at < DOUBLE_CLICK_MS &&
          Math.hypot(
            (event.x - hit.x) * window.innerWidth,
            (event.y - hit.y) * window.innerHeight,
          ) <=
            spot.getBoundingClientRect().width / 2 + snap
        if (target !== spot && !alongside) {
          setCheck((current) => advanceCheck(current, 'miss'))
        }
      }),
    [subscribe],
  )

  // Keeps the keyboard on the spot that is up now.
  useEffect(() => {
    if (!finished) {
      spotRef.current?.focus()
    }
  }, [check.round, finished])

  if (!finished) {
    const spot = CHECK_SPOTS[check.round]
    return (
      <div className={styles.check}>
        <header className={styles.header}>
          <p className={styles.label}>{stepLabel('check')}</p>
          <h2 className={styles.title}>{headingFor('check')}</h2>
          <p className={styles.subtitle}>{subtitleFor('check')}</p>
          <p className={styles.count}>{checkCountText(check.round)}</p>
        </header>
        <button
          key={check.round}
          ref={spotRef}
          type="button"
          className={styles.spot}
          aria-label={checkCountText(check.round)}
          style={{ left: `${spot.x * 100}%`, top: `${spot.y * 100}%` }}
          onClick={() => {
            lastHitRef.current = { ...spot, at: performance.now() }
            setCheck((current) => advanceCheck(current, 'hit'))
          }}
        >
          Press
        </button>
        <div className={styles.cancel}>
          {/* A stray pinch here would throw away every measurement. */}
          <ActionButton data-no-hand onClick={cancelCalibration}>
            Cancel
          </ActionButton>
        </div>
      </div>
    )
  }

  const hits = check.hits
  const ready = isReady(hits)
  const rows = summaryRows(calibration.info?.summary ?? null)
  return (
    <Frame
      label={stepLabel('check')}
      title={resultHeading(hits)}
      subtitle={resultCountText(hits)}
      stage={
        <dl className={styles.rows}>
          {rows.map((row) => (
            <div key={row.label} className={styles.row}>
              <dt>{row.label}</dt>
              <dd>{row.value}</dd>
            </div>
          ))}
        </dl>
      }
      controls={
        <>
          <ActionButton
            primary={!ready}
            onClick={() => {
              setCheck(START_CHECK)
              redoCalibration()
            }}
          >
            Again
          </ActionButton>
          <ActionButton
            primary={ready}
            onClick={() => {
              onSave()
              saveCalibration()
            }}
          >
            {ready ? 'Save' : 'Save anyway'}
          </ActionButton>
        </>
      }
    />
  )
}
