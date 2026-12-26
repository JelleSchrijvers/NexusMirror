import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { distanceToRect, findTarget } from './targeting.ts'

describe('distanceToRect', () => {
  const rect = { left: 10, top: 20, right: 110, bottom: 60 }

  it('is zero inside and on the edges', () => {
    expect(distanceToRect(50, 40, rect)).toBe(0)
    expect(distanceToRect(10, 20, rect)).toBe(0)
  })

  it('measures straight-line distance outside the rectangle', () => {
    expect(distanceToRect(0, 40, rect)).toBe(10)
    expect(distanceToRect(50, 70, rect)).toBe(10)
    expect(distanceToRect(113, 64, rect)).toBe(5)
  })
})

// jsdom does no layout, so each test gives its buttons a fixed rectangle.
function place(button: HTMLButtonElement, left: number, top: number, width = 40, height = 40) {
  button.getBoundingClientRect = () =>
    ({
      left,
      top,
      width,
      height,
      right: left + width,
      bottom: top + height,
      x: left,
      y: top,
      toJSON: () => ({}),
    }) as DOMRect
  return button
}

function makeButton(text: string): HTMLButtonElement {
  const button = document.createElement('button')
  button.textContent = text
  return button
}

describe('findTarget', () => {
  let root: HTMLDivElement

  beforeEach(() => {
    root = document.createElement('div')
    document.body.appendChild(root)
  })

  afterEach(() => {
    root.remove()
  })

  it('returns the button that contains the point', () => {
    const first = place(makeButton('first'), 0, 0)
    const second = place(makeButton('second'), 100, 0)
    root.append(first, second)
    expect(findTarget(root, 110, 10, 0)).toBe(second)
  })

  it('snaps to the nearest button within the snap distance', () => {
    const near = place(makeButton('near'), 100, 0)
    const far = place(makeButton('far'), 300, 0)
    root.append(near, far)
    expect(findTarget(root, 150, 20, 60)).toBe(near)
  })

  it('returns null when no button is within the snap distance', () => {
    root.append(place(makeButton('far'), 300, 0))
    expect(findTarget(root, 150, 20, 60)).toBeNull()
  })

  it('ignores disabled buttons, even under the point', () => {
    const disabled = place(makeButton('off'), 0, 0)
    disabled.disabled = true
    root.append(disabled)
    expect(findTarget(root, 10, 10, 0)).toBeNull()
  })

  it('ignores buttons without size', () => {
    root.append(place(makeButton('empty'), 0, 0, 0, 0))
    expect(findTarget(root, 0, 0, 100)).toBeNull()
  })

  it('ignores buttons inside a hidden ancestor', () => {
    const wrapper = document.createElement('div')
    wrapper.hidden = true
    wrapper.append(place(makeButton('hidden'), 0, 0))
    root.append(wrapper)
    expect(findTarget(root, 10, 10, 0)).toBeNull()
  })

  it('only looks inside the given root', () => {
    const outside = place(makeButton('outside'), 0, 0)
    document.body.appendChild(outside)
    try {
      expect(findTarget(root, 10, 10, 0)).toBeNull()
    } finally {
      outside.remove()
    }
  })
})
