// The four dots of the reach step, as fractions of the screen, in the order
// the design numbers them: top left, top right, bottom right, bottom left.
export const REACH_SPOTS: readonly { x: number; y: number }[] = [
  { x: 0.11, y: 0.06 },
  { x: 0.89, y: 0.06 },
  { x: 0.89, y: 0.94 },
  { x: 0.11, y: 0.94 },
]

// The backend names the active dot by its position; find which dot that is.
export function reachSpotIndex(target: { x: number; y: number } | null): number | null {
  if (target === null) {
    return null
  }
  let nearest = 0
  let nearestDistance = Infinity
  REACH_SPOTS.forEach((spot, index) => {
    const distance = Math.hypot(spot.x - target.x, spot.y - target.y)
    if (distance < nearestDistance) {
      nearest = index
      nearestDistance = distance
    }
  })
  return nearest
}

export interface ReachHistory {
  // Completed dots reported by the backend, as the step counts them.
  index: number
  // The dot the backend currently points at, if any.
  active: number | null
  // Dots that were active earlier in this step and are no longer.
  done: number[]
}

// Keeps the same object when nothing changed, so a caller can compare by identity.
export function advanceReach(
  history: ReachHistory | null,
  index: number,
  active: number | null,
): ReachHistory {
  if (history === null || index < history.index) {
    // First report of the step, or a redo that started the dots again.
    return { index, active, done: [] }
  }
  if (active === history.active) {
    return history.index === index ? history : { ...history, index }
  }
  const left = history.active
  const done =
    left !== null && left !== active && !history.done.includes(left)
      ? [...history.done, left]
      : history.done
  return { index, active, done }
}
