# NexusMirror Project State

## Current version
0.1.0-dev

## Current milestone
NM-001 Foundation

## Milestone status
AWAITING USER ACCEPTANCE

## Completed milestones
None

## Implemented features
- Frontend: "Orbit" dashboard, portrait-first with a landscape fallback: time, weekday
  and date inside a 60-tick seconds ring with a day-progress arc; percentage of today
  passed; ISO week number
- Frontend: backend status indicator (checking / online / offline), polled every 5 seconds
- Frontend: self-hosted Sora font (`@fontsource-variable/sora`, OFL-1.1), works offline
- Backend: FastAPI app with `GET /api/health` returning `{"status": "ok", "version": "0.1.0-dev"}`
- Dev setup: Vite dev server proxies `/api` to the backend on 127.0.0.1:8000

Not implemented: hand tracking, gestures, application platform, WebSocket events,
production serving of the frontend by FastAPI, Weather, Calendar.

## Verification status

Before the Orbit redesign, on Windows: pytest 4/4, Vitest 18/18, oxlint 0 errors and
`vite build` all passed.

| Check of the redesign | Status | Where |
|---|---|---|
| Vitest 33/33, oxlint 0 errors, type check with TypeScript 7 and `vite build` | Passed | Windows |
| pytest 4/4 with httpx2, no warnings | Passed | Windows |
| Offline/online switch through the real Vite proxy | Pending | Windows |
| Layout at 1080x1920, 768x1366, 400x800, 1366x768, 1920x1080: no overlap or scrolling | Passed (esbuild bundle) | Chromium on Linux |
| Offline/online switch of backend status | Passed behind a stand-in proxy | Chromium on Linux |
| Dell Latitude 7280 hardware | Not tested | Dell (pending) |

## Current stack

| Component | Version | Source |
|---|---|---|
| React | 19.3.1 | frontend/package.json, package-lock.json |
| TypeScript | 7.1.2 | frontend/package.json, package-lock.json |
| Vite | 8.4.6 | frontend/package.json, package-lock.json |
| Vitest | 5.1.2 | frontend/package.json, package-lock.json |
| oxlint | 1.99.0 | frontend/package.json, package-lock.json |
| @fontsource-variable/sora | 6.0.0 | frontend/package.json, package-lock.json |
| FastAPI | 0.168.5 | backend/requirements.txt |
| uvicorn | 0.58.0 | backend/requirements.txt |
| pytest | 9.2.0 | backend/requirements-dev.txt |
| httpx2 | 2.18.2 | backend/requirements-dev.txt |
| Python | 3.14 (developed) | setup instructions in README.md |
| Node.js | 24 (developed); 22.12+ required | README.md |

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
- Early hardware spike on the Dell proposed after NM-002.
- Weather and Calendar postponed.

## Pending decisions
- Which display: probably a separate monitor, not decided yet. Rotating the Dell itself
  would also rotate its built-in webcam.
- Dell operating system
- Go-ahead for the hardware spike

## Known issues
None recorded

## Next action
Check the dashboard with the backend running (portrait, offline/online switch), then
accept the milestone and commit.

## Last review verdict
APPROVED WITH MINOR ISSUES (2026-12-26, Orbit redesign). The reviewer's condition, an
updated `package-lock.json` and passing Windows checks, was met the same day; the
percentage rounding issue is fixed.
