import type { ReactNode } from 'react'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { useHandControl } from '../hand/handControlContext.ts'
import { useSettings } from '../settings/settingsContext.ts'
import type { CalibrationEndReason } from '../types/tracking.ts'
import { CheckStep } from './CheckStep.tsx'
import { EndedStep, HandsStep, PinchStep, ReachStep, WaitingStep } from './CalibrationSteps.tsx'
import styles from './CalibrationScreen.module.css'

// Tab stays in the dialog: behind it are buttons that switch off hand control or
// change the camera, out of sight.
function cycleFocus(dialog: HTMLElement, backwards: boolean): void {
  const buttons = [...dialog.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')]
  if (buttons.length === 0) {
    dialog.focus()
    return
  }
  const current = buttons.indexOf(document.activeElement as HTMLButtonElement)
  const step = backwards ? -1 : 1
  const next = current < 0 ? (backwards ? buttons.length - 1 : 0) : current + step
  buttons[(next + buttons.length) % buttons.length].focus()
}

// Over the whole dashboard. Shows the calibration run while it is active, and
// the end of the run until it is dismissed. A cancelled run closes at once.
export function CalibrationScreen() {
  const { calibration, cancelCalibration } = useHandControl()
  const { settings } = useSettings()
  const { active, progress, lastEnded } = calibration
  const [dismissed, setDismissed] = useState<CalibrationEndReason | null>(null)
  const [wasActive, setWasActive] = useState(active)
  // Tells a failed save apart from any other failure.
  const [saving, setSaving] = useState(false)
  // A new run may end the same way as the last one, so it starts undismissed.
  if (active !== wasActive) {
    setWasActive(active)
    if (active) {
      setDismissed(null)
      setSaving(false)
    }
  }

  const ending: Exclude<CalibrationEndReason, 'cancelled'> | null =
    !active && lastEnded !== null && lastEnded !== 'cancelled' && lastEnded !== dismissed
      ? lastEnded
      : null
  const open = active || ending !== null

  const dialogRef = useRef<HTMLDivElement>(null)

  // Focus goes into the dialog and back to where it was when the dialog closes.
  useEffect(() => {
    if (!open) {
      return
    }
    const returnTo = document.activeElement instanceof HTMLElement ? document.activeElement : null
    const dialog = dialogRef.current
    if (dialog && !dialog.contains(document.activeElement)) {
      dialog.focus()
    }
    return () => returnTo?.focus()
  }, [open])

  const dismiss = () => {
    if (ending) {
      setDismissed(ending)
    }
  }
  // Escape is read from the listener's own render, so it always sees the current run.
  const onEscape = useEffectEvent(() => {
    if (active) {
      cancelCalibration()
    } else {
      dismiss()
    }
  })

  // Capture on window runs before the shell's Escape handler, which would otherwise
  // also go back a level in the app behind this dialog.
  useEffect(() => {
    if (!open) {
      return
    }
    const listener = (event: KeyboardEvent) => {
      if (event.key === 'Tab' && dialogRef.current) {
        event.preventDefault()
        cycleFocus(dialogRef.current, event.shiftKey)
        return
      }
      if (event.key !== 'Escape') {
        return
      }
      event.preventDefault()
      event.stopPropagation()
      onEscape()
    }
    window.addEventListener('keydown', listener, true)
    return () => window.removeEventListener('keydown', listener, true)
  }, [open])

  if (!open) {
    return null
  }

  let content: ReactNode
  if (ending) {
    content = <EndedStep key={ending} reason={ending} saving={saving} onClose={dismiss} />
  } else if (progress === null) {
    content = <WaitingStep onCancel={cancelCalibration} />
  } else {
    switch (progress.step) {
      case 'hands':
        content = (
          <HandsStep
            key="hands"
            progress={progress}
            handCount={settings.handCount}
            onCancel={cancelCalibration}
          />
        )
        break
      case 'reach':
        content = <ReachStep key="reach" progress={progress} onCancel={cancelCalibration} />
        break
      case 'pinch':
        content = <PinchStep key="pinch" progress={progress} onCancel={cancelCalibration} />
        break
      case 'check':
        content = <CheckStep key="check" onSave={() => setSaving(true)} />
        break
    }
  }

  return (
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-label="Calibration"
      tabIndex={-1}
      className={styles.screen}
    >
      {content}
    </div>
  )
}
