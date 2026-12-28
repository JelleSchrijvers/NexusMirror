// @vitest-environment jsdom
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { CalibrationState, HandControlValue, HandListener } from '../hand/handControlContext.ts'
import { HandControlContext, NO_CALIBRATION, TRACKING_OFF } from '../hand/handControlContext.ts'
import { DEFAULT_SETTINGS } from '../settings/settings.ts'
import { SettingsContext } from '../settings/settingsContext.ts'
import type { CalibrationProgressMessage } from '../types/tracking.ts'
import { CalibrationScreen } from './CalibrationScreen.tsx'

let calls: { cancel: number; redo: number; save: number }
let listeners: HandListener[]

function fakeValue(calibration: CalibrationState): HandControlValue {
  return {
    connection: 'connected',
    tracking: { ...TRACKING_OFF, state: 'active' },
    subscribe: (listener) => {
      listeners.push(listener)
      return () => {
        listeners = listeners.filter((known) => known !== listener)
      }
    },
    calibration,
    startCalibration: () => {},
    redoCalibration: () => {
      calls.redo += 1
    },
    saveCalibration: () => {
      calls.save += 1
    },
    cancelCalibration: () => {
      calls.cancel += 1
    },
  }
}

function screenWith(calibration: CalibrationState, handCount: 1 | 2 = 2): ReactNode {
  return (
    <SettingsContext value={{ settings: { ...DEFAULT_SETTINGS, handCount }, updateSettings: () => {} }}>
      <HandControlContext value={fakeValue(calibration)}>
        <CalibrationScreen />
      </HandControlContext>
    </SettingsContext>
  )
}

function progress(over: Partial<CalibrationProgressMessage>): CalibrationProgressMessage {
  return {
    v: 2,
    type: 'calibration.progress',
    step: 'hands',
    hand: null,
    index: 0,
    total: 1,
    progress: 0,
    target: null,
    hint: null,
    left_seen: false,
    right_seen: false,
    ...over,
  }
}

function running(current: CalibrationProgressMessage | null): CalibrationState {
  return { active: true, progress: current, info: null, lastEnded: null }
}

// A hand click far from every button, as a hand that missed would make.
function handMissed(): void {
  act(() => {
    for (const listener of [...listeners]) {
      listener({ v: 2, type: 'hand.click', hand: 'left', x: 0.01, y: 0.01 })
    }
  })
}

const testButton = (number: number) =>
  screen.getByRole('button', { name: `Button ${number} of 8` })

describe('CalibrationScreen', () => {
  beforeEach(() => {
    calls = { cancel: 0, redo: 0, save: 0 }
    listeners = []
  })

  afterEach(() => {
    cleanup()
  })

  it('shows nothing once a cancelled run is over', () => {
    render(screenWith({ ...NO_CALIBRATION, lastEnded: 'cancelled' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('shows the waiting step and cancels from it', () => {
    render(screenWith(running(null)))
    expect(screen.getByRole('dialog', { name: 'Calibration' })).toBeTruthy()
    expect(screen.getByText('Starting…')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(calls.cancel).toBe(1)
  })

  it('shows which hands are seen and the line below the bar', () => {
    render(
      screenWith(
        running(progress({ step: 'hands', left_seen: true, hint: 'show_hands', progress: 0.4 })),
      ),
    )
    expect(screen.getByRole('heading', { name: 'Hold up both hands' })).toBeTruthy()
    expect(screen.getByText('Left hand seen')).toBeTruthy()
    expect(screen.getByText('Right hand not seen')).toBeTruthy()
    expect(screen.getByText('Show your hands')).toBeTruthy()
    expect(screen.getByRole('progressbar', { name: 'Hands seen' }).getAttribute('aria-valuenow')).toBe('40')
  })

  it('asks for one hand in one-hand mode', () => {
    render(screenWith(running(progress({ step: 'hands' })), 1))
    expect(screen.getByRole('heading', { name: 'Hold up one hand' })).toBeTruthy()
    expect(screen.getByText('Left hand not seen')).toBeTruthy()
    expect(screen.queryByText('Right hand not seen')).toBeNull()
  })

  it('marks the dot the backend points at, not a fixed one', () => {
    render(
      screenWith(
        running(progress({ step: 'reach', index: 1, total: 4, progress: 0.5, target: { x: 0.89, y: 0.06 } })),
      ),
    )
    expect(screen.getByText('Dot 2 of 4')).toBeTruthy()
    const states = [...document.querySelectorAll('[data-state]')].map((dot) => dot.getAttribute('data-state'))
    expect(states).toEqual(['pending', 'active', 'pending', 'pending'])
  })

  it('counts pinches out of the total the backend sends', () => {
    render(screenWith(running(progress({ step: 'pinch', hand: 'right', index: 3, total: 5 }))))
    expect(screen.getByRole('heading', { name: 'Pinch five times' })).toBeTruthy()
    expect(screen.getByText('Right hand')).toBeTruthy()
    expect(screen.getByText('3 of 5')).toBeTruthy()
  })

  it('counts test buttons hit and missed, then saves a good result', () => {
    render(screenWith(running(progress({ step: 'check' }))))
    fireEvent.click(testButton(1))
    handMissed()
    handMissed()
    expect(screen.getByRole('button', { name: 'Button 3 of 8' })).toBeTruthy()
    for (let number = 3; number <= 8; number += 1) {
      fireEvent.click(testButton(number))
    }
    expect(screen.getByRole('heading', { name: 'Ready to use' })).toBeTruthy()
    expect(screen.getByText('You hit 7 of 8 test buttons')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(calls.save).toBe(1)
  })

  it('keeps the hand off Cancel while testing, and counts that pinch as a miss', () => {
    render(screenWith(running(progress({ step: 'check' }))))
    const cancel = screen.getByRole('button', { name: 'Cancel' })
    expect(cancel.hasAttribute('data-no-hand')).toBe(true)
    handMissed()
    handMissed()
    expect(screen.getByRole('button', { name: 'Button 2 of 8' })).toBeTruthy()
    fireEvent.click(cancel)
    expect(calls.cancel).toBe(1)
  })

  it('does not count the other hand pinching along with a hit as a miss', () => {
    render(screenWith(running(progress({ step: 'check' }))))
    fireEvent.click(testButton(1))
    const alongside = () =>
      act(() => {
        for (const listener of [...listeners]) {
          // Where button 1 was.
          listener({ v: 2, type: 'hand.click', hand: 'right', x: 0.14, y: 0.2 })
        }
      })
    alongside()
    handMissed()
    // One real miss: button 2 is still up.
    expect(testButton(2)).toBeTruthy()
    handMissed()
    expect(testButton(3)).toBeTruthy()
  })

  it('says that saving failed when the run fails after Save', () => {
    const { rerender } = render(screenWith(running(progress({ step: 'check' }))))
    for (let number = 1; number <= 8; number += 1) {
      fireEvent.click(screen.getByRole('button', { name: `Button ${number} of 8` }))
    }
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    rerender(screenWith({ ...NO_CALIBRATION, lastEnded: 'failed' }))
    expect(screen.getByText('Saving failed. Your old settings are unchanged.')).toBeTruthy()
  })

  it('offers Again first and Save anyway for a weak result', () => {
    render(screenWith(running(progress({ step: 'check' }))))
    for (let round = 0; round < 8; round += 1) {
      handMissed()
      handMissed()
    }
    expect(screen.getByRole('heading', { name: 'Not quite there yet' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Save anyway' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Again' }))
    expect(calls.redo).toBe(1)
    expect(screen.getByRole('button', { name: 'Button 1 of 8' })).toBeTruthy()
  })

  it('lists the saved calibration in words on the result', () => {
    render(
      screenWith({
        ...running(progress({ step: 'check' })),
        info: {
          calibrated_at: null,
          summary: { reach: 'large', left_pinch: 'weak', right_pinch: null, smoothing: 'normal' },
        },
      }),
    )
    for (let number = 1; number <= 8; number += 1) {
      fireEvent.click(testButton(number))
    }
    expect(screen.getByText('Set to a wide reach')).toBeTruthy()
  })

  it('says Escape cancels, and does not also reach the page behind', () => {
    let reachedPage = 0
    const page = () => {
      reachedPage += 1
    }
    window.addEventListener('keydown', page)
    render(screenWith(running(progress({}))))
    const notPrevented = fireEvent.keyDown(document.body, { key: 'Escape' })
    window.removeEventListener('keydown', page)
    expect(calls.cancel).toBe(1)
    expect(reachedPage).toBe(0)
    expect(notPrevented).toBe(false)
  })

  it('keeps Tab inside the dialog', () => {
    render(
      <>
        <button type="button">Behind</button>
        {screenWith(running(progress({})))}
      </>,
    )
    const cancel = screen.getByRole('button', { name: 'Cancel' })
    for (const shiftKey of [false, false, true]) {
      expect(fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Tab', shiftKey })).toBe(false)
      expect(document.activeElement).toBe(cancel)
    }
  })

  it('moves focus into the dialog and back to the control that opened it', () => {
    const ui = (calibration: CalibrationState) => (
      <>
        <button type="button">Open</button>
        {screenWith(calibration)}
      </>
    )
    const { rerender } = render(ui(NO_CALIBRATION))
    const opener = screen.getByRole('button', { name: 'Open' })
    opener.focus()
    rerender(ui(running(progress({}))))
    expect(document.activeElement).toBe(screen.getByRole('dialog'))
    rerender(ui(NO_CALIBRATION))
    expect(document.activeElement).toBe(opener)
  })

  it('shows Saved and then closes by itself', async () => {
    render(screenWith({ ...NO_CALIBRATION, lastEnded: 'saved' }))
    expect(screen.getByText('Saved')).toBeTruthy()
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 1600))
    })
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('explains a stopped run and closes when asked', () => {
    render(screenWith({ ...NO_CALIBRATION, lastEnded: 'failed' }))
    expect(screen.getByText('Calibration stopped. Your old settings are unchanged.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('shows the end of a new run although the same end was dismissed before', () => {
    const failed: CalibrationState = { ...NO_CALIBRATION, lastEnded: 'failed' }
    const { rerender } = render(screenWith(failed))
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    rerender(screenWith(running(progress({}))))
    rerender(screenWith(failed))
    expect(screen.getByText('Calibration stopped. Your old settings are unchanged.')).toBeTruthy()
  })

  it('explains a timeout', () => {
    render(screenWith({ ...NO_CALIBRATION, lastEnded: 'timeout' }))
    expect(screen.getByText('Stopped: calibration took too long')).toBeTruthy()
  })
})
