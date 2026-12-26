// @vitest-environment jsdom
import { act, cleanup, render } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { CalendarApp } from './CalendarApp.tsx'

function shown() {
  return {
    month: document.querySelector('caption')?.textContent,
    today: document.querySelector('[aria-current="date"]')?.textContent,
  }
}

describe('CalendarApp', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it('moves to the new day, month and year at midnight while it is open', () => {
    vi.setSystemTime(new Date(2026, 11, 31, 23, 59, 59))
    render(<CalendarApp />)
    expect(shown()).toEqual({ month: 'December 2026', today: '31' })

    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(shown()).toEqual({ month: 'January 2027', today: '1' })
  })
})
