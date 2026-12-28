# NexusMirror

NexusMirror is an open-source smart mirror platform: a dark dashboard shown on a
screen behind a half-transparent mirror, running on an old laptop. The dashboard has
a clock, a launcher with three built-in apps, and a backend status check. Optional
hand control lets you point and click with one or both hands in front of the webcam.

## Status

- Version: `0.1.0-dev`
- Stage: milestone NM-004 Two hands and calibration (completed). NM-001 Foundation and
  NM-002 Modular application platform are complete. NM-003 Hand control is committed
  (a0ab498) and improved in NM-004.
- Working: "Orbit" clock (local time, weekday and date inside a seconds ring with
  an arc for the day), percentage of the day passed, ISO week number, launcher with
  the built-in apps, backend status indicator, `GET /api/health` endpoint, and hand
  control with one or two hands: an open-hand pointer and pinch clicks per hand, with a
  calibration run that measures reach and pinch (from a webcam or the simulator).
- Measured on the development laptop, not on the Dell. See `docs/PROJECT_STATE.md`.
- Not yet implemented: swipe and fist gestures, WebSocket events other than hand
  control, link apps and an app store, production serving of the frontend, and
  installation on the target laptop.

## Features

- **Launcher:** the Apps button opens a grid with one tile per built-in app. Tap or
  click a tile to open it. Back returns to the launcher, and Close returns to the
  dashboard.
- **Calendar:** the current month, with today highlighted. It shows no events yet.
- **System:** whether the backend is reachable, its version, and when it was last
  checked.
- **Settings:** 24-hour or 12-hour time, show or hide the percentage of the day
  that has passed, hand control on or off, and the camera number (0 to 3). Settings
  are saved in the browser's local storage.
- **Hand control:** an open hand moves a ring-shaped cursor, and a pinch clicks.
  See [Hand control](#hand-control).
- **Keyboard:** Tab moves between controls, Enter activates the focused control, and
  Escape goes back one step: from an app to the launcher, and from the launcher to
  the dashboard.

## Screen layout

The dashboard is designed for a **portrait** screen (1080 x 1920) and scales with
the viewport; the middle stays black so you can see yourself in the mirror. On a
landscape screen the ring is centred, the details move to the corners, and an open
app covers the ring.

## Requirements

- Node.js 22.13+ (22.x), 24.x, or 26+, as required by Vitest 5 and jsdom 29. Developed with Node 24.
- Python 3.14. Developed with Python 3.14.
- A webcam is optional. Only hand control uses it, and the simulator needs none.

The dashboard uses the Sora font (SIL Open Font License 1.1), installed from npm
as `@fontsource-variable/sora` and served locally, so it needs no internet at
runtime.

## Setup and run (Windows Command Prompt)

Run these from the repository root in a fresh clone.

```bat
py -3.14 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -r backend\requirements-dev.txt
cd frontend
npm ci
cd ..
```

Open two terminals.

Terminal 1, backend:

```bat
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
```

Terminal 2, frontend:

```bat
cd frontend
npm run dev
```

Open http://localhost:5173 in a browser. The backend health check is at
http://127.0.0.1:8000/api/health. Stop each server with Ctrl+C.

### Linux (not yet tested on the target laptop)

```bash
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
cd frontend && npm ci && cd ..
```

```bash
# terminal 1
cd backend && .venv/bin/python -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000

# terminal 2
cd frontend && npm run dev
```

## Hand control

Hand control finds your hands in the webcam picture and turns each into a pointer. It is
off by default. Frames are processed in memory on this computer by MediaPipe Hand
Landmarker and then discarded. Only the pointer position and the pinch state reach
the browser.

### 1. Download the hand model

The model file is not in the repository: `backend/models/` is listed in `.gitignore`,
and its licence is not stated, so it is not redistributed. Download it once from the
backend folder.

Windows Command Prompt:

```bat
cd backend
if not exist models mkdir models
curl -L -o models\hand_landmarker.task https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/resolve/main/hand_landmarker.task
cd ..
```

Linux:

```bash
mkdir -p backend/models
curl -L -o backend/models/hand_landmarker.task https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/resolve/main/hand_landmarker.task
```

The file must be at `backend/models/hand_landmarker.task`, or point
`NEXUSMIRROR_MODEL_PATH` to another location (see below).

### 2. Find your camera number

The laptop's built-in webcam is usually 0. To see which number each camera has, run
this from the backend folder:

```bat
cd backend
.venv\Scripts\python tools\measure_tracking.py --list
```

It opens cameras 0 to 4, shows each one for a few seconds with its number, and
prints which ones work. Press q or Esc to stop.

### 3. Turn it on

Open **Settings** in the launcher, set **Hand control** to **1 hand** or **2 hands**, and choose the
**Camera** number. Settings offers 0 to 3. The line under "Hand control" shows the
status (see Troubleshooting).

### 4. Point and pinch

- **Point:** the ring follows the base of your index finger. Keep the hand open and
  inside the middle of the picture: the zone is 20% to 80% of the width and 15% to 70%
  of the height. Moving the hand right moves the ring right, as in a mirror.
- **Pinch:** touch the tip of your thumb to the tip of your index finger, then release.
  A pinch clicks the button under the ring, or the nearest button within a short
  distance. Open your hand wide after the ring appears before you pinch: a hand that
  appears already pinched does not click.
- The ring appears after the hand has been in view for 0.2 seconds, and disappears
  when the hand has been out of view for more than 0.4 seconds.
- The ring stays still while you hold a pinch.
- With two hands, the left hand has a cyan ring and the right hand an amber one. Each
  aims and clicks on its own.

### Calibration

With the default values a pinch that does not close far enough never clicks, so calibrate
before you rely on hand control.

**How to start:** open **Settings**, go to **Calibration**, and press **Calibrate**. The
button is enabled only while the camera is running, that is, when the status line says
"Show your open hand". Use the mouse for this press.

The run has four steps:

1. **Hands:** hold your open hand (or both hands) still for 2 seconds.
2. **Reach:** point at four dots in turn, one second each. Move only as far as is
   comfortable, then hold still.
3. **Pinch:** pinch five times with each hand.
4. **Try it:** press eight test buttons with your hand. Seven or more is ready. Then press
   **Save**, or **Again** to start the run over. **Save anyway** keeps a result below seven.

Cancel or Escape at any point keeps your old values. A minute without progress stops the
run, and the old values stay.

Tips:

- Stand where you normally stand in front of the mirror.
- Use even light on your hands. A strong light behind you makes the picture dark.
- Do not cross your hands during the run.
- Calibrate again after you move the laptop or the camera.

**Where the values are stored:** `backend/data/calibration.json`, one entry per camera
number. It holds numbers, the label swap setting, pinch quality words (clear or weak) and
the time of the save. It holds no images. The folder is listed in `.gitignore`, so the file
is not committed. The path can be changed with `NEXUSMIRROR_CALIBRATION_PATH` (see below).

**To reset to the defaults:** stop the backend with Ctrl+C, delete `backend/data/calibration.json`,
and start the backend again. Deleting the file resets every camera.

The simulator keeps its calibration in memory only, so a simulated run never changes the
file. Details are in [docs/gestures.md](docs/gestures.md).

### Without a camera (simulator)

Set `NEXUSMIRROR_TRACKING_SOURCE=simulator` before starting the backend. Two fake hands
move across the screen and pinch now and then, and **Calibrate** in Settings runs a
scripted calibration. The simulator does not
use the webcam or the model file. See the examples below.

### Privacy

- Camera frames stay in memory on this computer. They are not saved, not logged and
  not sent over a network.
- The backend sends only the status, the pointer position, the pinch state, the click
  position and, during a calibration run, its progress and saved summary. No images.
- The backend listens on `127.0.0.1` only (see below).
- `requirements.txt` pins `mediapipe==0.10.32`. The comment there says that builds
  from 0.10.35 on contain a Google usage uploader that cannot be switched off. Do not
  upgrade MediaPipe without checking this again. The measurement tool sends no images
  and saves none.

## Environment variables

The backend reads these when it starts. Restart it after you change them.

| Variable | Default | Meaning |
|---|---|---|
| `NEXUSMIRROR_TRACKING_SOURCE` | `camera` | `camera` uses the webcam. `simulator` uses a fake hand. Any other value stops the backend at startup. |
| `NEXUSMIRROR_MODEL_PATH` | `backend/models/hand_landmarker.task` | Path to the hand model file. |
| `NEXUSMIRROR_TRACKING_FPS` | `15` | Camera frames processed per second, from 1 to 30. |
| `NEXUSMIRROR_DETECTION_CONFIDENCE` | `0.7` | Minimum confidence for a hand, above 0 and at most 1. A wrong value stops the backend at startup. |
| `NEXUSMIRROR_CALIBRATION_PATH` | `backend/data/calibration.json` | Where calibrations are saved. The simulator keeps them in memory only. |

Set them for one run. PowerShell (the variables last until you close the window or
run `Remove-Item Env:NAME`):

```powershell
cd backend
$env:NEXUSMIRROR_TRACKING_SOURCE = "simulator"
$env:NEXUSMIRROR_TRACKING_FPS = "10"
.venv\Scripts\python -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
```

Bash (the variables last for this command only):

```bash
cd backend
NEXUSMIRROR_TRACKING_SOURCE=simulator NEXUSMIRROR_TRACKING_FPS=10 \
  .venv/bin/python -m uvicorn app.main:app --reload --reload-dir app --host 127.0.0.1 --port 8000
```

## Why the backend listens on 127.0.0.1

Always start uvicorn with `--host 127.0.0.1`. Do not use `0.0.0.0` or another address.

The hand control WebSocket can switch on the camera. Browsers do not apply CORS rules
to WebSockets, so any web page open in the browser could try to connect to it. The
backend therefore accepts a WebSocket only when its origin is localhost. That check
assumes that only this computer can connect, which is true only while the server
listens on `127.0.0.1`.

## Tests and checks

```bat
cd backend
.venv\Scripts\python -m pytest
cd ..
```

```bat
cd frontend
npm test
npm run lint
npm run build
cd ..
```

## Developing apps

Apps are built into the frontend and registered in `frontend/src/apps/registry.ts`.
[docs/app-development.md](docs/app-development.md) explains how to add one, the
layout rules, the shared hooks and the error boundary.

## Troubleshooting

### Dashboard and backend

- **"Backend offline" on the dashboard:** the uvicorn server is not running, or
  port 8000 is used by another program. Start the backend in terminal 1 and check
  http://127.0.0.1:8000/api/health.
- **`http proxy error: /api/health` with `ECONNREFUSED 127.0.0.1:8000` in terminal 2:**
  same cause, the backend is not running. The dashboard recovers by itself once it is.
- **Port 5173 in use:** Vite picks the next free port and prints it in the terminal.
  Open that URL instead.
- **"This app stopped" in an app:** the app threw an error. Go back and open it
  again. The browser console shows the technical details.

### Hand control status (shown under "Hand control" in Settings)

- **"Connecting…"**: the page is opening the connection to the backend. If it stays,
  the backend is not running. See the next entry.
- **"No connection to the backend"**: start the backend in terminal 1 and check
  http://127.0.0.1:8000/api/health. The page retries by itself, after 1, 2, 4 and then
  5 seconds.
- **"Starting camera…"**: the camera is opening. The first frame can take up to about
  5 seconds. If the text stays, check the backend terminal.
- **"Show your open hand"**: tracking works and no hand is found yet. Hold an open hand
  in the middle of the picture, with enough light. This is the normal waiting state.
- **"Camera busy or missing: try another"**: the chosen
  camera cannot be opened, or it gives no picture. Close Teams, Zoom, a browser or the
  Camera app, choose another number (run `tools\measure_tracking.py --list`), and check
  Windows Settings > Privacy & security > Camera. Then turn Hand control off and on again.
- **"Camera stopped"**: the camera gave no picture for more than 2 seconds. It may be
  unplugged or in use by another app. Reconnect it, then turn Hand control off and on again.
- **"Hand model missing: see README"**: `backend/models/hand_landmarker.task` does not
  exist. Download it (see Hand control, step 1), or set `NEXUSMIRROR_MODEL_PATH`. Then
  turn Hand control off and on again.
- **"Hand tracking stopped working"**: the backend could not load the detector or hit
  an unexpected error. Read the backend terminal. If it says MediaPipe or OpenCV is
  missing or broken, run `.venv\Scripts\python -m pip install -r requirements.txt`
  from the backend folder. Then restart the backend.

### Calibration

- **A pinch does not click:** the default thresholds may not fit your hand. Press
  **Calibrate** with the mouse, and run the four steps.
- **The cyan ring is on your right hand (or the amber ring on your left):** run Calibrate
  again and show **both hands** in step 1. With one hand, calibration keeps the current
  left/right setting.
- **"Saving failed. Your old settings are unchanged."**: the file could not be written.
  Often another program has `backend/data/calibration.json` open, such as an editor or a
  virus scanner. Close it and calibrate again. The backend terminal logs the cause.
- **"Calibration stopped. Your old settings are unchanged."**: the run failed. Read the
  backend terminal, then try again.
- **"Stopped: calibration took too long"**: the run did not get further for 60 seconds.
  Start it again and keep moving through the steps.
- **"That did not fit. Let's try again"** (reach step): point farther out, toward the
  edge of the picture, and move between the dots.

## Privacy and network

The backend binds to `127.0.0.1` only, so it is not reachable from other machines
on the network. The frontend talks to the backend through the Vite dev proxy
(`/api` and `/ws` to `127.0.0.1:8000`), so no cross-origin requests are made. Settings
are stored only in the browser's local storage on this machine. Camera frames stay in
the backend's memory (see Hand control, Privacy).

## Project structure

```text
backend/                FastAPI app (app/api, app/schemas, app/main.py),
  app/tracking/         camera, hand detection, pointer, calibration and its saved values,
                        simulator, WebSocket manager
  data/                 calibration.json, created by Calibrate (not in git)
  tools/                measure_tracking.py (camera list and speed measurement)
  models/               hand model file (not in git; see Hand control)
  tests/                pytest tests
frontend/
  src/apps/             built-in apps and the registry (registry.ts)
  src/components/       shared UI (PillButton) and the clock and status components
  src/calibration/      calibration run screens and their text
  src/hand/             hand control: connection, pointer ring, targeting
  src/health/           backend health provider and context
  src/hooks/            shared hooks (useNow)
  src/services/         HTTP call to the health endpoint
  src/settings/         settings model, local storage and context
  src/shell/            launcher, app window, error boundary, navigation
  src/types/            MirrorApp, API and tracking message types
  src/utils/            time and ring helpers
docs/                   PROJECT_STATE.md, app-development.md, gestures.md
CHANGELOG.md            release notes
```

## Known limitations

- Hand control is an open-hand pointer per hand and a pinch click. There are no swipe
  or fist gestures yet. A mouse or the keyboard is still needed for anything else.
- Calibration is saved per camera number. Two-hand calibration sets the left/right
  labels; the default left/right setting has not been confirmed on a real camera.
- Calibrate is enabled only while the camera is running.
- Measured only on the development laptop so far. The Dell is
  still pending.
- On the development laptop, the detector reported a hand in 27 of 60 frames with no
  hand in view. See [docs/gestures.md](docs/gestures.md).
- Only built-in apps work. Link apps are typed but show a message until they are
  implemented in a later milestone.
- Calendar shows the current month only, with no events. System shows only the
  backend connection.
- Settings are stored per browser, not per account or device.
- The frontend is served only by the Vite dev server; there is no production
  serving by FastAPI yet.
- Not yet verified on the target Dell Latitude 7280.

## License

[MIT](LICENSE)
