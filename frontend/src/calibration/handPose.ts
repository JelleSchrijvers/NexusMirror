// The 21 landmarks of a hand on a 0..100 grid, copied from the approved calibration
// designs (design/calib.py). Index 0 is the wrist; the edges follow the hand's bones.
export type Landmark = readonly [number, number]

export const OPEN_HAND: readonly Landmark[] = [
  [50, 100], [36, 90], [24, 78], [16, 66], [9, 56], [36, 56], [32, 38], [30, 27],
  [28, 16], [49, 52], [48, 32], [47, 20], [47, 8], [61, 55], [63, 37], [64, 26],
  [65, 15], [72, 62], [77, 48], [80, 40], [83, 31],
]

// Thumb and index finger meet; the other fingers stay as they are.
export const PINCH_HAND: readonly Landmark[] = [
  [50, 100], [36, 90], [24, 78], [12, 68], [6, 58], [36, 56], [22, 42], [10, 45],
  [7, 54], [49, 52], [48, 32], [47, 20], [47, 8], [61, 55], [63, 37], [64, 26],
  [65, 15], [72, 62], [77, 48], [80, 40], [83, 31],
]

export const HAND_EDGES: readonly (readonly [number, number])[] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [5, 9], [9, 10],
  [10, 11], [11, 12], [9, 13], [13, 14], [14, 15], [15, 16], [13, 17], [17, 18],
  [18, 19], [19, 20], [0, 17],
]
