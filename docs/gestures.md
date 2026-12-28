# Hand control: pointer, pinch and calibration

This document describes how NexusMirror turns a webcam picture into pointers and
clicks. It covers what exists today: an open-hand pointer and a pinch click for each of
up to two hands, and a calibration run that measures your reach and pinch for each
camera. Swipe and fist gestures are not implemented.

The code is in `backend/app/tracking/` (Python) and `frontend/src/hand/` and
`frontend/src/calibration/` (React). The message format is in
`backend/app/schemas/tracking.py` and `frontend/src/types/tracking.ts`.

## Pipeline from camera to click

```text
Camera (camera.py)               newest frame only, 640x480 requested
   |
Processing rate (camera_source.py)  at most NEXUSMIRROR_TRACKING_FPS per second
   |
Detection (detector.py)          resize to 640 px wide, MediaPipe finds up to 2 hands
   |                             -> 21 image points (0..1) and 21 world points (metres)
Left or right (hands.py)         label for a new hand, then continuity by position
   |
Pointer (pointer.py)             one tracker per hand: pinch ratio, zone, smoothing, appear/lost timing, click
   |                             values come from the saved calibration of the camera, if any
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
- **Active zone:** the mirrored image is cut to a zone and stretched to the screen. The
  default zone is x from 0.20 to 0.80 and y from 0.15 to 0.70 (`zone_left`, `zone_right`,
  `zone_top`, `zone_bottom` in `PointerConfig`). Calibration replaces it with a zone fitted
  to your four reach dots (see Calibration). The formula is
  `screen_x = (1 - x - left) / (right - left)` and `screen_y = (y - top) / (bottom - top)`.
  Values outside 0..1 are clamped to the edge, so the cursor stops at the screen edge.
- **Screen:** the protocol sends `x` and `y` as fractions of the browser window, origin
  top-left. The frontend multiplies them by `window.innerWidth` and `window.innerHeight`.
- **Pointer point:** the position is landmark 5, the index finger knuckle. It moves
  least while the thumb and index finger close, so a click does not drag the cursor.
- **Smoothing:** a One Euro filter runs on x and y separately. The default is `min_cutoff`
  1.2 and `beta` 4.0. Calibration sets `min_cutoff` between 0.5 and 2.0 from the jitter it
  measures on your resting hand: a steadier hand gets a higher value, which smooths less.
  It smooths strongly when the hand is still and less when it moves fast. While pinched,
  the position is frozen.

## Pinch ratio, thresholds and hysteresis

The pinch ratio is the distance between thumb tip (landmark 4) and index tip (landmark 8),
divided by the distance between wrist (0) and middle knuckle (9). It uses MediaPipe's 3D
world points in metres. A flat image makes a hand that points at the camera look shorter,
which inflates a 2D ratio even when the fingers touch.

| State change | Default rule | Setting |
|---|---|---|
| Pinch starts | ratio < 0.70 | `pinch_enter` |
| Pinch ends | ratio > 0.85 | `pinch_release` |
| Between 0.70 and 0.85 | state does not change (hysteresis) | |

Each hand has its own pair of thresholds. A calibration replaces the defaults for that
hand and camera. The calibration works from the closed and open ratios measured in step 3:

- enter = closed + 0.45 × (open − closed), but never lower than the deepest pinch
  measured + 0.02;
- release = closed + 0.70 × (open − closed), but at least 0.06 above enter.

It also gives each hand a quality word. **Clear** needs a gap of at least 0.35 between
open and closed, and pinch minima that differ by no more than 0.25. Otherwise the quality
is **weak**. A gap below 0.20 is too unclear: the hand's pinch is measured again once, and
if it is still unclear the hand keeps the thresholds it already used, marked **weak**.

The gap between the two thresholds stops a ratio that hovers near one value from
starting and ending pinches many times.

Measured on the development laptop, not the Dell, with the 3D ratio:

- open hand: 1.02 to 1.30
- closed (thumb and index touching): 0.37 to 0.64

Both ranges lie clear of the default thresholds. The numbers come from one run of
`tools/measure_tracking.py`; see `docs/PROJECT_STATE.md`.

## Guards against accidental clicks

| Guard | Setting | What it prevents |
|---|---|---|
| Appear delay | `appear_seconds` 0.2 s | A flicker in the picture showing a cursor or clicking |
| Open first | the pinch must have gone above `pinch_release` since the hand appeared | A hand that appears already pinched clicking at once |
| Gap rule | `lost_seconds` 0.4 s | A short loss keeps cursor and pinch state. A longer loss hides the cursor and starts again. |
| Return from gap | a return after more than `blink_seconds` 0.25 s with the ratio at or below `pinch_release` disarms the click until the ratio goes above `pinch_release` | Fingers that closed while the hand was out of view. A gap of 0.25 s or less does not count, because a fast pinch can make the detector miss a frame |
| One click per pinch | pinched state until release | Repeated clicks while the fingers stay together |
| Click position | `click_lookback_seconds` 0.12 s | The fingers pulling the hand before the click, so the click uses the position from before the pinch |
| Timestamps | equal or earlier time changes nothing | Zero or negative time steps in the filter |
| Detection confidence | `NEXUSMIRROR_DETECTION_CONFIDENCE`, default 0.7 | Weak detections of a hand |
| Button check (browser) | only visible, enabled buttons; a button covered by another element is skipped | Clicks landing on hidden or covered controls |
| Snap (browser) | nearest button within 48 units of the 64-unit ring (`SNAP_UNITS` in `HandCursor.tsx`) | Missing a small button by a few pixels |

Known limit: on the development laptop, the detector reported a hand in 27 of 60 frames
while no hand was in view. The appear delay and the open-first rule reduce the effect on
clicks, but this has not been measured on the Dell or with a real hand in use.

## Left and right

MediaPipe returns hands in no fixed order and its left/right label can flip, so
`hands.py` uses the label only for a new hand and then follows each hand by position.
Camera frames are not mirrored, and MediaPipe's labels assume a mirrored picture, so
the default is to swap the labels (`SWAP_LABELS`, on). This default has not been confirmed
on a real camera.

A calibration with both hands in view compares the labels with the positions: the user's
right hand is normally on the left of the picture, so if the hand labelled "left" is the
one on the left of the picture, the stored swap is flipped. A calibration with one hand
keeps the stored setting. The swap is saved per camera. Two detections that lie almost on top of each other count as
one hand.

## Message protocol v2

Every message has `"v": 2`. The frontend ignores messages with another `v`, and the
backend ignores client messages that do not match the schema. The endpoint is
`/ws/tracking`. The Vite dev server proxies `/ws` to the backend.

Server to browser:

```json
{"v": 2, "type": "tracking.status", "state": "active", "error": null, "camera": 0}
{"v": 2, "type": "hand.pointer", "hand": "left", "visible": true, "x": 0.512, "y": 0.402, "pinched": false}
{"v": 2, "type": "hand.click", "hand": "left", "x": 0.512, "y": 0.402}
{"v": 2, "type": "calibration.progress", "step": "reach", "hand": null, "index": 1, "total": 4, "progress": 0.5, "target": {"x": 0.9, "y": 0.1}, "hint": "hold_still", "left_seen": true, "right_seen": true}
{"v": 2, "type": "calibration.ended", "reason": "saved"}
{"v": 2, "type": "calibration.info", "calibrated_at": null, "summary": null}
```

- `tracking.status` states: `off`, `starting`, `active`, `error`. Error values:
  `camera_unavailable`, `camera_lost`, `model_missing`, `tracking_failed`.
- `calibration.ended` reasons: `saved`, `cancelled`, `timeout`, `failed`.
- `tracking.status` and `calibration.info` go to every connected client. `hand.pointer`
  and `hand.click` go only to clients that sent `tracking.start`; while one client
  calibrates, clicks and visible pointers go to that client only. `calibration.progress`
  and `calibration.ended` go only to the client that is calibrating.
- A slow client keeps only the newest pointer of each hand and the newest progress, and
  never loses a click or a status. A client more than 64 messages behind is disconnected
  with code 1013.

Browser to server:

```json
{"v": 2, "type": "tracking.start", "camera": 0, "hands": 2}
{"v": 2, "type": "tracking.stop"}
{"v": 2, "type": "calibration.start"}
```

The other calibration commands are `calibration.redo`, `calibration.save` and
`calibration.cancel`.

- `camera` must be an integer from 0 to 9 and `hands` 1 or 2. A string such as `"1"` is
  refused. A different number of hands restarts tracking, as a different camera does.
- Unknown fields are refused. Binary messages and messages over 1024 characters are ignored.
- A connection from a page whose origin is not localhost is closed with code 1008 before
  it is accepted.

A new message type can be added without a version change, because the frontend ignores
types it does not know. Changing or removing an existing field needs a new `v`.

## Calibration

Calibration is started from **Settings > Calibration > Calibrate**. The button is enabled
only while tracking is active, that is, once the camera is running. Only one client
calibrates at a time. A run ends when that client disconnects or stops tracking, when
tracking restarts, or when the user presses **Cancel** or Escape. While a run measures, no
pointer is shown and no click is sent. In the last step the new values are tried out, and
only **save** keeps them. Cancel and an unsaved end keep the old values. The measuring
itself is in `backend/app/tracking/calibration.py`. The simulator has its own scripted run.

| Step | What the user does | Notes |
|---|---|---|
| 1. Hands | holds the open hand(s) still for 2 s | Open: pinch ratio 0.75 or more, or 0.5 or more with the index and at least two other fingers stretched. A knuckle may drift at most 0.04 of the image during the hold |
| 2. Reach | points at four dots, 1 s each | Either hand, chosen per dot. The first dot counts only at least 0.04 of the image above where the hands were held in step 1, so a pause with the hands lowered or apart does not. Later dots count only if the hand moved since the last dot and is where that dot can be. A hand that holds still for 4 s without filling a dot gets a "reach up" hint before the first dot; after it, the step starts again with a "did not fit" hint. The zone is fitted to the four dots, kept inside 0.02 to 0.98, and rejected if narrower than 0.15 or shorter than 0.12 |
| 3. Pinch | pinches five times with each hand | Sets the thresholds described above. Measured per hand. If a hand no longer opens to 0.88 of its step 1 ratio (but to 0.75 or more), the open ratio follows what it reached in the last 3 s. Two pinches of the other hand, with none of the asked one, show a hint; the sides are not swapped automatically |
| 4. Check | presses eight test buttons by hand | The hand cannot press Cancel here, and other pages get no clicks. A button is skipped after two hand clicks that missed it. Seven or more hits count as ready |

A minute without getting further than before ends the run as `timeout`; the old values stay.
The check step also ends that way three minutes after it began.
If the run cannot finish or cannot save, it ends as `failed`.

### Saved values

`FileCalibrationStore` (`calibration_store.py`) writes `backend/data/calibration.json`,
or the file in `NEXUSMIRROR_CALIBRATION_PATH`. The file has a format version and one entry
per camera number. Each entry holds the zone, `min_cutoff`, `beta`, the enter and release
thresholds per hand, the pinch quality words (`clear` or `weak`), the label swap flag and
the time of the save. It holds no images. Saving writes a temporary file and then replaces
the old one, retrying up to three times if Windows holds the old file open. If the save
fails, the old file stays and the screen says that the old settings are unchanged.

The file is read at every tracking start. A file it cannot understand gives a warning and
the default values. It is renamed to `calibration.json.bad` at the next save, so nothing
is lost silently. One bad entry does not affect the other cameras. The simulator keeps its
calibration in memory, so that it cannot overwrite real measurements.

## Where to tune

| What | Where | Notes |
|---|---|---|
| Default pinch thresholds, default zone, timings, default filter | `PointerConfig` in `backend/app/tracking/pointer.py` | Dataclass defaults, used before the first calibration. There are no environment variables for these. Tests: `backend/tests/test_pointer.py` |
| Calibration constants (hold time, reach dots, pinch rules, timeout) | `backend/app/tracking/calibration.py` | Tests: `backend/tests/test_calibration.py` |
| Processing rate, detection confidence, model path | `NEXUSMIRROR_TRACKING_FPS`, `NEXUSMIRROR_DETECTION_CONFIDENCE`, `NEXUSMIRROR_MODEL_PATH`, or `CameraConfig` in `backend/app/tracking/config.py` | See the README |
| Snap distance and ring size | `SNAP_UNITS`, `RING_UNITS` in `frontend/src/hand/HandCursor.tsx` | |
| Ring colours (cyan left, amber right) | `--color-hand-left` and `--color-hand-right` in `frontend/src/index.css` | |
| Highlight on the pointed button | `frontend/src/index.css` | |

To choose default values for your own hand and camera, run `tools/measure_tracking.py` with
`--preview`. It prints the ratio ranges and the thresholds it would pick for that run.
Change one value at a time and measure again. For a personal setup, Calibrate is the
normal way to change the values.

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
