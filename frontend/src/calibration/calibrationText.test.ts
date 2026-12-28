import { describe, expect, it } from 'vitest'
import {
  checkCountText,
  countWord,
  endedText,
  headingFor,
  hintText,
  pinchCountText,
  reachCountText,
  resultCountText,
  resultHeading,
  seenText,
  stepLabel,
  summaryRows,
} from './calibrationText.ts'

describe('headingFor', () => {
  it('asks for one or both hands', () => {
    expect(headingFor('hands', { handCount: 2, total: 1 })).toBe('Hold up both hands')
    expect(headingFor('hands', { handCount: 1, total: 1 })).toBe('Hold up one hand')
  })

  it('takes the pinch count from the backend', () => {
    expect(headingFor('pinch', { handCount: 2, total: 5 })).toBe('Pinch five times')
  })
})

describe('hintText', () => {
  it('gives no line when the backend has no hint', () => {
    expect(hintText('hands', null)).toBe('')
  })

  it('gives the too-small message for the reach step only', () => {
    expect(hintText('reach', 'too_unclear')).toBe("That did not fit. Let's try again")
    expect(hintText('reach', 'reach_up')).toBe('Reach up toward the dot')
    expect(hintText('pinch', 'wrong_hand')).toContain('your other hand')
    expect(hintText('pinch', 'too_unclear')).toBe('Not clear enough. Pinch a little further')
  })

  it('says show, hold or open in the words of the step', () => {
    expect(hintText('hands', 'show_hands')).toBe('Show your hands')
    expect(hintText('hands', 'open_hand')).toBe('Open your hands')
    expect(hintText('reach', 'show_hands')).toBe('Show your hand')
    expect(hintText('pinch', 'open_hand')).toBe('Open your hand')
    expect(hintText('pinch', 'hold_still')).toBe('Hold still')
  })
})

describe('step texts', () => {
  it('numbers the steps out of four', () => {
    expect(stepLabel('hands')).toBe('Step 1 of 4')
    expect(stepLabel('check')).toBe('Step 4 of 4')
  })

  it('says whether a hand is seen', () => {
    expect(seenText('left', true)).toBe('Left hand seen')
    expect(seenText('right', false)).toBe('Right hand not seen')
  })

  it('counts dots as the user sees them', () => {
    expect(reachCountText(2, 4)).toBe('Dot 3 of 4')
    expect(pinchCountText(3, 5)).toBe('3 of 5')
    expect(checkCountText(0)).toBe('Button 1 of 8')
  })

  it('spells small counts as words', () => {
    expect(countWord(5)).toBe('five')
    expect(countWord(12)).toBe('12')
  })

  it('says how the test went', () => {
    expect(resultHeading(7)).toBe('Ready to use')
    expect(resultHeading(6)).toBe('Not quite there yet')
    expect(resultCountText(7)).toBe('You hit 7 of 8 test buttons')
  })

  it('explains each way a run can end', () => {
    expect(endedText('saved')).toBe('Saved')
    expect(endedText('timeout')).toBe('Stopped: calibration took too long')
    expect(endedText('failed')).toBe('Calibration stopped. Your old settings are unchanged.')
  })
})

describe('summaryRows', () => {
  const summary = {
    reach: 'normal' as const,
    left_pinch: 'clear' as const,
    right_pinch: null,
    smoothing: 'strong' as const,
  }

  it('lists reach, pinches and steadiness in words', () => {
    expect(summaryRows(summary)).toEqual([
      { label: 'Reach', value: 'Set to your arms' },
      { label: 'Left pinch', value: 'Clear' },
      { label: 'Steadiness', value: 'A little more smoothing' },
    ])
  })

  it('hides a pinch row for a hand that was not measured', () => {
    expect(summaryRows(summary).map((row) => row.label)).not.toContain('Right pinch')
  })

  it('shows the pinch rows for a weak pinch too', () => {
    const rows = summaryRows({ ...summary, right_pinch: 'weak' })
    expect(rows).toContainEqual({ label: 'Right pinch', value: 'Needs a firmer pinch' })
  })

  it('still has reach and steadiness without a summary', () => {
    expect(summaryRows(null)).toEqual([
      { label: 'Reach', value: 'Not measured' },
      { label: 'Steadiness', value: 'Not measured' },
    ])
  })
})
