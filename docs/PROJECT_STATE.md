# NexusMirror Project State

## Current version
0.1.0-dev

## Current milestone
NM-004 Two hands and calibration (link apps and app store come after hand control is tuned)

## Milestone status
COMPLETED

## Completed milestones
- NM-001 Foundation: completed 2026-12-26, accepted by the project owner, commit 0d9a69e.
- NM-002 Modular application platform: completed, accepted by the project owner, commit 13b171a.
- NM-003 Hand control: committed as a0ab498 ("experimental hand control"). The project owner
  tried it: it works, but poorly. Improved and accepted in NM-004.

## Working features

### Tested in software
Covered by automated tests in the repository (`backend/tests`, `frontend/src/hand`,
`frontend/src/calibration`, `frontend/src/types/tracking.test.ts`). The results are under
Verification status.

- Backend: `GET /api/health` returns `{"status": "ok", "version": "0.1.0-dev"}`.
- Backend: WebSocket `/ws/tracking`, protocol v2, origin check, shared tracking manager
  (one camera source for all clients), error statuses.
- Backend: two hands. Left and right labels are assigned for a new hand and then followed
  by position (`hands.py`). Each hand has its own pointer and pinch tracker.
- Backend: pointer logic (`pointer.py`): pinch ratio in 3D, hysteresis, appear and lost
  timing, One Euro smoothing, click position from a short lookback, guards.
- Backend: calibration run (`calibration.py`, `calibration_runner.py`, `calibration_session.py`):
  hands, reach, pinch and check steps; timeout; save, redo and cancel.
- Backend: calibration store (`calibration_store.py`): one file per camera number, saved
  by temporary file and replace; a bad file gives a warning and the defaults; the simulator
  keeps its calibration in memory.
- Backend: camera source with frame grabber, stall detection, and error statuses;
  simulator source.
- Backend: `tools/measure_tracking.py` helper functions.
- Frontend: hand control provider and connection with reconnect, pointer rings (cyan left,
  amber right), click to nearest button (`targeting.ts`), status texts in Settings.
- Frontend: calibration screens (`frontend/src/calibration`) with the four steps, the
  result with Again and Save, and Cancel or Escape.
- Frontend: Settings for hand control (Off, 1 hand, 2 hands), camera (0 to 3) and
  Calibrate (enabled only while tracking is active).
- Frontend: "Orbit" dashboard, launcher, built-in apps Calendar, System and Settings,
  and the per-app error boundary (from NM-001 and NM-002).

### Pending on real hardware
Checked in software only so far. Still open on the development laptop's real camera and on the Dell:

- Left and right labels on a real camera: the default label swap (`SWAP_LABELS`) is not
  confirmed. Calibration with two hands can change it.
- Real pinch ratios for the calibration of a real hand.
- Two-hand speed (frame rate and latency) on the development laptop and on the Dell.
- Saving the calibration file on Windows.
- Hand control on the Dell Latitude 7280: not tested.
- Measurement on the Dell: not done.

### Software results with a SYNTHETIC user (not a real hand)
These come from a synthetic user in the test suite. They are not a real-hand result.

- Pinch clicks with the default thresholds: 0 to 2 of 8 test buttons hit.
- After calibration with the same synthetic user: 7 to 8 of 8 test buttons hit.

### Measured on the development laptop (not the Dell)
Measured with `tools/measure_tracking.py` with the preview window on, during NM-003:

- Processed frames: 15.0 per second.
- Inference time: 23.3 ms average, 26.9 ms at p95.
- CPU: about 97% of one core.
- 3D pinch ratio: open hand 1.02 to 1.30; closed (touching) 0.37 to 0.64.
- Pinches counted: 5 of 5.
- False detections: a hand was reported in 27 of 60 frames with no hand in view.

Not implemented: swipe and fist gestures, WebSocket events other than hand control, link
apps and app store (still open after hand control is accepted), Weather, Calendar events,
NeuroPlan (a later milestone), production serving of the frontend by FastAPI.

## Verification status

Verification for NM-004. Tests were run on Linux, not on the Windows development laptop.

| Check | Status | Where |
|---|---|---|
| Backend pytest (`backend/tests`) | Passed on Linux, Python 3.13: 222 tests | Windows (pending) |
| Frontend tests (Vitest) | 174 tests passed in a stand-in runner; real Vitest not run yet | Windows (pending) |
| Frontend oxlint, type check with TypeScript 7.1.2, `vite build` | Not run yet | Windows (pending) |
| Calibration saving to `backend/data/calibration.json` | Covered by tests on Linux | Windows (pending) |
| Real-camera check: left/right labels, real pinch ratios | Not done | Development laptop (pending) |
| Two-hand speed | Not measured | Development laptop and Dell (pending) |
| Real-hand acceptance test (point, pinch, click, calibration) | Accepted by the user (2026-12-28); hit and click counts not recorded | Development laptop |
| Calibration saved on Windows | Done (2026-12-28, camera 1): both pinches clear, strong smoothing, MediaPipe labels the other way round than the built-in default | Development laptop |
| Measurement on the Dell Latitude 7280 | Not done | Dell (pending) |

Carried over from NM-002, still pending on Windows: Vitest, oxlint and `vite build` with
TypeScript 7.1.2; pytest; offline/online switch through the real Vite proxy.

## Current stack

| Component | Version | Source |
|---|---|---|
| React | 19.3.1 | frontend/package.json, package-lock.json |
| TypeScript | 7.1.2 | frontend/package.json, package-lock.json |
| Vite | 8.4.6 | frontend/package.json, package-lock.json |
| Vitest | 5.1.2 | frontend/package.json, package-lock.json |
| oxlint | 1.99.0 | frontend/package.json, package-lock.json |
| @fontsource-variable/sora | 6.0.0 | frontend/package.json, package-lock.json |
| jsdom (dev, tests only) | 29.1.1 | frontend/package.json, package-lock.json |
| @testing-library/react (dev, tests only) | 16.3.3 | frontend/package.json, package-lock.json |
| @testing-library/dom (dev, tests only) | 10.4.2 | frontend/package.json, package-lock.json |
| FastAPI | 0.168.5 | backend/requirements.txt |
| uvicorn | 0.58.0 | backend/requirements.txt |
| websockets | 17.4 | backend/requirements.txt |
| mediapipe | 0.10.32 (pinned; see Decisions) | backend/requirements.txt |
| pytest | 9.2.0 | backend/requirements-dev.txt |
| httpx2 | 2.18.2 | backend/requirements-dev.txt |
| Python | 3.14 (developed); tests run on 3.13 in Linux | setup instructions in README.md |
| Node.js | 24 (developed); 22.13+, 24 or 26+ required | README.md |

## Hardware target
- Dell Latitude 7280
- Intel Core i5-6300U
- 8 GB RAM
- Integrated graphics (Intel HD Graphics 520)
- Built-in webcam

## Decisions
- Portrait is the primary screen layout; landscape is a fallback.
- Orbit dashboard design chosen on 2026-12-26.
- Vite proxy in development and FastAPI serving the build in production, instead of CORS.
  Production serving is not implemented yet.
- Develop natively on Windows.
- NM-002: apps open in the free zone below the clock. In landscape they cover the ring.
- NM-002: built-in app registry; no router or state library.
- NM-003: hand control runs in the backend. Frames are processed in memory and never
  stored, logged or sent; the browser receives only pointer, click, status and calibration
  messages.
- NM-003: the WebSocket accepts only localhost origins, and the backend listens on
  127.0.0.1 only.
- NM-003: pointer uses the index knuckle. Default pinch thresholds are 0.70 (enter) and
  0.85 (release) on the 3D ratio, with hysteresis.
- NM-003: mediapipe pinned to 0.10.32. The comment in `requirements.txt` says builds from
  0.10.35 on contain a Google usage uploader that cannot be switched off. Do not upgrade
  without a new decision.
- NM-003: Settings offers camera numbers 0 to 3; the backend accepts 0 to 9.
- NM-004: up to two hands, each with its own pointer and pinch click.
- NM-004: calibration is measured per camera and saved in `backend/data/calibration.json`
  (gitignored). It replaces the default zone, smoothing and pinch thresholds for that camera.
- NM-004: message protocol v2 (`"v": 2`) adds the calibration messages. Protocol v1 is no
  longer accepted by the frontend.
- NM-004: the simulator keeps its calibration in memory, so a simulated run never overwrites
  real measurements.
- Link apps and an app store come next. Spotify, Instagram and TikTok are added as links.
- No custom Spotify player, because it needs Spotify Premium.
- NeuroPlan later as a built-in app through its existing API (read-only first; a later milestone).
- Early hardware spike on the Dell proposed after hand control is accepted.
- Dev dependencies jsdom, @testing-library/react and @testing-library/dom are used by tests only.
- Weather postponed. Calendar shows the current month only; events are postponed.

## Pending decisions
- Which display: probably a separate monitor, not decided yet. Rotating the Dell itself
  would also rotate its built-in webcam.
- Dell operating system
- Go-ahead for the hardware spike

## Known issues

- Hand control works with a real hand, but the quality is still poor (first try, 2026-12-27,
  on NM-003). NM-004 adds two hands and calibration; the user accepted it on 2026-12-28.
- The detector reported a hand in 27 of 60 frames with no hand in view (development
  laptop measurement, NM-003). The appear delay and the open-first rule limit the effect on
  clicks; this is not yet measured in real use.

## Next action
1. The explanation and a short video.
2. Then more gestures.

The Dell measurement stays pending.

## Last review verdict
NM-002: APPROVED WITH MINOR ISSUES (2026-12-26). The minor issues were fixed afterwards: missing
tests for midnight rollover, the poll interval, focus after Back and the 12-hour clock; an
unneeded `useMemo`; the Node version; focus after an app crash.

NM-004: CHANGES REQUIRED (2026-12-27): the reach step could get stuck without a hint. Fixed
afterwards and covered by tests; the fix itself was not reviewed again.
