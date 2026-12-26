// The ring is drawn in SVG units around (0, 0), starting at 12 o'clock.

// An SVG arc whose end equals its start draws nothing, so a full day is capped
// just short of a circle. The lower bound keeps a visible mark at midnight.
const MIN_FRACTION = 0.01
const MAX_FRACTION = 0.999

// Path of a clockwise arc covering `fraction` (0 to 1) of a circle.
export function arcPath(fraction: number, radius: number): string {
  const clamped = Math.min(MAX_FRACTION, Math.max(MIN_FRACTION, fraction))
  const angle = clamped * 2 * Math.PI
  const x = (radius * Math.sin(angle)).toFixed(1)
  const y = (-radius * Math.cos(angle)).toFixed(1)
  const largeArc = clamped > 0.5 ? 1 : 0

  return `M0 ${-radius}A${radius} ${radius} 0 ${largeArc} 1 ${x} ${y}`
}
