# Hand control: pointer and pinch

This document describes how NexusMirror turns a webcam picture into a pointer and
clicks. It covers what exists today: one open-hand pointer and one pinch click. Swipe
and fist gestures are not implemented.

The code is in `backend/app/tracking/` (Python) and `frontend/src/hand/` (React). The
message format is in `backend/app/schemas/tracking.py` and
`frontend/src/types/tracking.ts`.

## Pipeline from camera to click

```text
Camera (camera.py)               newest frame only, 640x480 requested
   |
Processing rate (camera_source.py)  at most NEXUSMIRROR_TRACKING_FPS per second
   |
Detection (detector.py)          resize to 640 px wide, MediaPipe finds up to 1 hand
   |                             -> 21 image points (0..1) and 21 world points (metres)
Pointer (pointer.py)             pinch ratio, zone, smoothing, appear/lost timing, click
   |
Manager and WebSocket (manager.py, api/tracking.py)
   |                             hand.pointer and hand.click go only to clients that asked
   |
Browser (HandControlProvider.tsx) -> HandCursor.tsx moves the ring, findTarget() picks a button
```

Frames stay in memory. The backend never stores, logs or sends them (see
`camera_source.py`). Only the messages in the protocol section leave the backend.

## Coordinate system

- **Camera image:** MediaPipe gives each landmark as a fraction of the image, from 0 to 1.
  The origin is the top-left corner, x grows to the right and y grows downwards.
- **Mirroring:** x is flipped (`1 - x`) before anything else, so moving your hand to the
  right moves the ring to the right, as in a mirror.
- **Active zone:** the mirrored image is cut to a zone and stretched to the screen.
  The zone is x from 0.20 to 0.80 and y from 0.15 to 0.70 (`zone_left`, `zone_right`,
  `zone_top`, `zone_bottom` in `PointerConfig`). The formula is
  `screen_x = (1 - x - 0.20) / 0.60` and `screen_y = (y - 0.15) / 0.55`. Values outside
  0..1 are clamped to the edge, so the cursor stops at the screen edge.
- **Screen:** the protocol sends `x` and `y` as fractions of the browser window, origin
  top-left. The frontend multiplies them by `window.innerWidth` and `window.innerHeight`.
- **Pointer point:** the position is landmark 5, the index finger knuckle. It moves
  least while the thumb and index finger close, so a click does not drag the cursor.
- **Smoothing:** a One Euro filter runs on x and y separately (`min_cutoff` 1.2,
  `beta` 4.0). It smooths strongly when the hand is still and less when it moves fast.
  While pinched, the position is frozen.

## Pinch ratio, thresholds and hysteresis

The pinch ratio is the distance between thumb tip (landmark 4) and index tip (landmark 8),
divided by the distance between wrist (0) and middle knuckle (9). It uses MediaPipe's 3D
world points in metres. A flat image makes a hand that points at the camera look shorter,
which inflates a 2D ratio even when the fingers touch.

| State change | Rule | Setting |
|---|---|---|
| Pinch starts | ratio < 0.70 | `pinch_enter` |
| Pinch ends | ratio > 0.85 | `pinch_release` |
| Between 0.70 and 0.85 | state does not change (hysteresis) | |

The gap between the two thresholds stops a ratio that hovers near one value from
starting and ending pinches many times.

Measured on the development laptop, not the Dell, with the 3D ratio:

- open hand: 1.02 to 1.30
- closed (thumb and index touching): 0.37 to 0.64

Both ranges lie clear of the thresholds. The numbers come from one run of
`tools/measure_tracking.py`; see `docs/PROJECT_STATE.md`.

## Guards against accidental clicks

| Guard | Setting | What it prevents |
|---|---|---|
| Appear delay | `appear_seconds` 0.2 s | A flicker in the picture showing a cursor or clicking |
| Open first | ratio above 0.85 since the hand appeared | A hand that appears already pinched clicking at once |
| Gap rule | `lost_seconds` 0.4 s | A short loss keeps cursor and pinch state. A longer loss hides the cursor and starts again. |
| Return from gap | closed fingers must open first | Fingers that closed while the hand was out of view |
| One click per pinch | pinched state until release | Repeated clicks while the fingers stay together |
| Click position | `click_lookback_seconds` 0.12 s | The fingers pulling the hand before the click, so the click uses the position from before the pinch |
| Timestamps | equal or earlier time changes nothing | Zero or negative time steps in the filter |
| Detection confidence | `NEXUSMIRROR_DETECTION_CONFIDENCE`, default 0.7 | Weak detections of a hand |
| Button check (browser) | only visible, enabled buttons; a button covered by another element is skipped | Clicks landing on hidden or covered controls |
| Snap (browser) | nearest button within 48 units of the 64-unit ring (`SNAP_UNITS` in `HandCursor.tsx`) | Missing a small button by a few pixels |

Known limit: on the development laptop, the detector reported a hand in 27 of 60 frames
while no hand was in view. The appear delay and the open-first rule reduce the effect on
clicks, but this has not been measured on the Dell or with a real hand in use.

## Message protocol v1

Every message has `"v": 1`. The frontend ignores messages with another `v`, and the
backend ignores client messages that do not match the schema. The endpoint is
`/ws/tracking`. The Vite dev server proxies `/ws` to the backend.

Server to browser:

```json
{"v": 1, "type": "tracking.status", "state": "active", "error": null, "camera": 0}
{"v": 1, "type": "hand.pointer", "visible": true, "x": 0.512, "y": 0.402, "pinched": false}
{"v": 1, "type": "hand.click", "x": 0.512, "y": 0.402}
```

- `tracking.status` states: `off`, `starting`, `active`, `error`. Error values:
  `camera_unavailable`, `camera_lost`, `model_missing`, `tracking_failed`.
- `tracking.status` goes to every connected client. `hand.pointer` and `hand.click` go only
  to clients that sent `tracking.start`.
- A slow client keeps only the newest pointer message, and never loses a click or a
  status. A client more than 64 messages behind is disconnected with code 1013.

Browser to server:

```json
{"v": 1, "type": "tracking.start", "camera": 0}
{"v": 1, "type": "tracking.stop"}
```

- `camera` must be an integer from 0 to 9. A string such as `"1"` is refused.
- Unknown fields are refused. Binary messages and messages over 1024 characters are ignored.
- A connection from a page whose origin is not localhost is closed with code 1008 before
  it is accepted.

A new message type can be added without a version change, because the frontend ignores
types it does not know. Changing or removing an existing field needs `v` 2.

## Where to tune

| What | Where | Notes |
|---|---|---|
| Pinch thresholds, zone, timings, filter | `PointerConfig` in `backend/app/tracking/pointer.py` | Dataclass defaults. There are no environment variables for these. Tests: `backend/tests/test_pointer.py` |
| Processing rate, detection confidence, model path | `NEXUSMIRROR_TRACKING_FPS`, `NEXUSMIRROR_DETECTION_CONFIDENCE`, `NEXUSMIRROR_MODEL_PATH`, or `CameraConfig` in `backend/app/tracking/config.py` | See the README |
| Snap distance and ring size | `SNAP_UNITS`, `RING_UNITS` in `frontend/src/hand/HandCursor.tsx` | |
| Highlight on the pointed button | `frontend/src/index.css` | |

To choose values for your own hand and camera, run `tools/measure_tracking.py` with
`--preview`. It prints the ratio ranges and the thresholds it would pick for that run.
Change one value at a time and measure again.

## How to add a gesture later

Only the open-hand pointer and the pinch click exist. Swipe and fist are planned but not
implemented. To add a gesture:

1. Write a pure function from the landmarks to a value, in the style of `pinch_ratio`
   in `pointer.py`, and test it with pytest.
2. Give the gesture a small state machine with the same guards: two thresholds for
   hysteresis, a time before it counts, and one event per gesture.
3. Add a message type in `backend/app/schemas/tracking.py` and mirror it in
   `frontend/src/types/tracking.ts` and in `parseServerMessage`.
4. Extend `HandEvent` in `frontend/src/hand/handControlContext.ts` and handle the event in
   the component that needs it.
5. Test the state machine in software, then measure it on the Dell with a real hand before
   the gesture is used for anything.
