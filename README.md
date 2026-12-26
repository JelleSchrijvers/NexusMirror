# NexusMirror

NexusMirror is an open-source smart mirror platform: a dark dashboard shown on a
screen behind a half-transparent mirror, running on an old laptop. The current
version has a clock dashboard, a launcher with three built-in apps, and a backend
status check. Hand tracking and gestures are **planned**, not implemented.

## Status

- Version: `0.1.0-dev`
- Stage: milestone NM-002 Modular application platform (in review). NM-001
  Foundation is complete.
- Working: "Orbit" clock (local time, weekday and date inside a seconds ring with
  an arc for the day), percentage of the day passed, ISO week number, launcher with
  the built-in apps, backend status indicator, `GET /api/health` endpoint
- Not yet implemented: hand tracking, gestures, WebSocket events, link apps and an
  app store (NM-003), production serving of the frontend, installation on the
  target laptop

## Features

- **Launcher:** the Apps button opens a grid with one tile per built-in app. Tap or
  click a tile to open it. Back returns to the launcher, and Close returns to the
  dashboard.
- **Calendar:** the current month, with today highlighted. It shows no events yet.
- **System:** whether the backend is reachable, its version, and when it was last
  checked.
- **Settings:** 24-hour or 12-hour time, and show or hide the percentage of the day
  that has passed. Settings are saved in the browser's local storage.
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
- No webcam is needed yet.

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

- **"Backend offline" on the dashboard:** the uvicorn server is not running, or
  port 8000 is used by another program. Start the backend in terminal 1 and check
  http://127.0.0.1:8000/api/health.
- **`http proxy error: /api/health` with `ECONNREFUSED 127.0.0.1:8000` in terminal 2:**
  same cause, the backend is not running. The dashboard recovers by itself once it is.
- **Port 5173 in use:** Vite picks the next free port and prints it in the terminal.
  Open that URL instead.
- **"This app stopped" in an app:** the app threw an error. Go back and open it
  again. The browser console shows the technical details.

## Privacy and network

The backend binds to `127.0.0.1` only, so it is not reachable from other machines
on the network. The frontend talks to the backend through the Vite dev proxy
(`/api` to `127.0.0.1:8000`), so no cross-origin requests are made. Settings are
stored only in the browser's local storage on this machine.

## Project structure

```text
backend/                FastAPI app (app/api, app/schemas, app/main.py), pytest tests
frontend/
  src/apps/             built-in apps and the registry (registry.ts)
  src/components/       shared UI (PillButton) and the clock and status components
  src/health/           backend health provider and context
  src/hooks/            shared hooks (useNow)
  src/services/         HTTP call to the health endpoint
  src/settings/         settings model, local storage and context
  src/shell/            launcher, app window, error boundary, navigation
  src/types/            MirrorApp and API types
  src/utils/            time and ring helpers
docs/                   PROJECT_STATE.md (project status), app-development.md
CHANGELOG.md            release notes
```

## Known limitations

- No hand tracking or gestures yet. Use the mouse or the keyboard.
- Only built-in apps work. Link apps are typed but show a message until NM-003.
- Calendar shows the current month only, with no events. System shows only the
  backend connection.
- Settings are stored per browser, not per account or device.
- The frontend is served only by the Vite dev server; there is no production
  serving by FastAPI yet.
- Not yet verified on the target Dell Latitude 7280.

## License

[MIT](LICENSE)
