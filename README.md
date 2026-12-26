# NexusMirror

NexusMirror is an open-source smart mirror platform: a dark dashboard shown on a
screen behind a half-transparent mirror, running on an old laptop. The current
version is a minimal foundation: a clock dashboard and a backend status check.
Hand tracking and the application platform are **planned**, not implemented.

## Status

- Version: `0.1.0-dev`
- Stage: early development (milestone NM-001 Foundation)
- Working: "Orbit" clock (local time, weekday and date inside a seconds ring with
  an arc for the day), percentage of the day passed, ISO week number, backend
  status indicator, `GET /api/health` endpoint
- Not yet implemented: hand tracking, gestures, application platform, WebSocket
  events, production serving of the frontend, installation on the target laptop

## Screen layout

The dashboard is designed for a **portrait** screen (1080 x 1920) and scales with
the viewport; the middle stays black so you can see yourself in the mirror. On a
landscape screen the ring is centred and the details move to the corners.

## Requirements

- Node.js 22.12+ (22.x), 24.x, or 26+, as required by Vitest 5. Developed with Node 24.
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

## Troubleshooting

- **"Backend offline" on the dashboard:** the uvicorn server is not running, or
  port 8000 is used by another program. Start the backend in terminal 1 and check
  http://127.0.0.1:8000/api/health.
- **`http proxy error: /api/health` with `ECONNREFUSED 127.0.0.1:8000` in terminal 2:**
  same cause, the backend is not running. The dashboard recovers by itself once it is.
- **Port 5173 in use:** Vite picks the next free port and prints it in the terminal.
  Open that URL instead.

## Privacy and network

The backend binds to `127.0.0.1` only, so it is not reachable from other machines
on the network. The frontend talks to the backend through the Vite dev proxy
(`/api` to `127.0.0.1:8000`), so no cross-origin requests are made.

## Project structure

```text
backend/     FastAPI app (app/api, app/schemas), pytest tests
frontend/    React + TypeScript + Vite app (src/components, src/hooks, src/services)
docs/        PROJECT_STATE.md (project status)
```

## Known limitations

- Only the clock dashboard, backend status and health endpoint exist.
- The frontend is served only by the Vite dev server; there is no production
  serving by FastAPI yet.
- Not yet verified on the target Dell Latitude 7280.

## License

[MIT](LICENSE)
