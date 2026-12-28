// Two hands pinching one button at nearly the same moment mean one click.
export const DOUBLE_CLICK_MS = 300

export interface RectLike {
  left: number
  top: number
  right: number
  bottom: number
}

// Zero when the point is inside the rectangle, so one value covers both cases.
export function distanceToRect(x: number, y: number, rect: RectLike): number {
  const dx = Math.max(rect.left - x, 0, x - rect.right)
  const dy = Math.max(rect.top - y, 0, y - rect.bottom)
  return Math.hypot(dx, dy)
}

function isHidden(element: HTMLElement): boolean {
  for (let node: Element | null = element; node; node = node.parentElement) {
    if (node instanceof HTMLElement && node.hidden) {
      return true
    }
    const style = getComputedStyle(node)
    if (style.display === 'none' || style.visibility === 'hidden') {
      return true
    }
  }
  return false
}

// A button counts as covered when another element sits on its centre, such as
// a dialog or a sticky header. jsdom has no elementFromPoint, so there it is skipped.
function isCovered(element: HTMLElement, rect: DOMRect): boolean {
  if (typeof document.elementFromPoint !== 'function') {
    return false
  }
  const hit = document.elementFromPoint(
    rect.left + rect.width / 2,
    rect.top + rect.height / 2,
  )
  return hit !== null && !element.contains(hit)
}

// Prefers a button under the point. Otherwise takes the nearest one within
// snapPx, so a hand that is just off a small pill still selects it.
export function findTarget(
  root: ParentNode,
  clientX: number,
  clientY: number,
  snapPx: number,
): HTMLElement | null {
  let nearest: HTMLElement | null = null
  let nearestDistance = Infinity

  for (const button of root.querySelectorAll<HTMLButtonElement>('button')) {
    // data-no-hand: for mouse and keyboard only, so a stray pinch cannot press it.
    if (button.disabled || button.hasAttribute('data-no-hand') || isHidden(button)) {
      continue
    }
    const rect = button.getBoundingClientRect()
    if (rect.width === 0 || rect.height === 0 || isCovered(button, rect)) {
      continue
    }
    const distance = distanceToRect(clientX, clientY, rect)
    if (distance === 0) {
      return button
    }
    if (distance <= snapPx && distance < nearestDistance) {
      nearest = button
      nearestDistance = distance
    }
  }
  return nearest
}
