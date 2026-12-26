# NexusMirror Project State

## Current version
0.1.0-dev

## Current milestone
NM-002 Modular application platform

## Milestone status
AWAITING USER ACCEPTANCE

## Completed milestones
- NM-001 Foundation: completed 2026-12-26, accepted by the project owner, commit 0d9a69e.

## Implemented features
- Frontend: "Orbit" dashboard, portrait-first with a landscape fallback: time, weekday
  and date inside a 60-tick seconds ring with a day-progress arc; percentage of today
  passed; ISO week number
- Frontend: backend status indicator (checking / online / offline), polled every 5 seconds
- Frontend: self-hosted Sora font (`@fontsource-variable/sora`, OFL-1.1), works offline
- Frontend (NM-002): launcher with one tile per built-in app; app window with a Back
  button and Escape; focus moves to the opened app
- Frontend (NM-002): built-in apps Calendar (current month, today marked, no events),
  System (backend state, version, last check) and Settings (12/24-hour time, show or
  hide the percentage of the day passed; saved in localStorage)
- Frontend (NM-002): app registry in `frontend/src/apps/registry.ts`; shared hooks
  `useNow`, `useSettings`, `useBackendHealth`; shared `PillButton`
- Frontend (NM-002): per-app error boundary; the app shows "This app stopped" and the
  dashboard keeps running
- Frontend (NM-002): keyboard navigation with Tab, Enter and Escape
- Frontend (NM-002): link app type declared (`kind: 'link'`); the shell shows "Link apps
  are not supported yet."
- Backend: FastAPI app with `GET /api/health` returning `{"status": "ok", "version": "0.1.0-dev"}`
- Dev setup: Vite dev server proxies `/api` to the backend on 127.0.0.1:8000
- Documentation: `docs/app-development.md` (adding a built-in app)

Not implemented: hand tracking, gestures, WebSocket events, production serving of the
frontend by FastAPI, link apps and app store (NM-003), Weather, Calendar events,
NeuroPlan (NM-004).

## Verification status

Verification for NM-002. Nothing has been run on Windows for this milestone yet.

| Check | Status | Where |
|---|---|---|
| Type check with TypeScript 6.0.3 (Linux stand-in; the project pins TypeScript 7.1.2) | Passed | Linux |
| Unit tests with a node:test stand-in (Vitest is not runnable on this Linux setup) | Passed (reported) | Linux |
| Browser checks in Chromium at 1080x1920, 768x1366, 400x800, 1366x768 and 1920x1080: no overlap, no scrolling of the dashboard, no console errors, keyboard path | Passed | Chromium on Linux |
| Vitest, oxlint, type check with TypeScript 7.1.2, `vite build` | Pending | Windows |
| pytest | Pending | Windows |
| Offline/online switch through the real Vite proxy | Pending | Windows |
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
| jsdom (dev, tests only) | 29.1.1 | frontend/package.json, package-lock.json |
| @testing-library/react (dev, tests only) | 16.3.3 | frontend/package.json, package-lock.json |
| @testing-library/dom (dev, tests only) | 10.4.2 | frontend/package.json, package-lock.json |
| FastAPI | 0.168.5 | backend/requirements.txt |
| uvicorn | 0.58.0 | backend/requirements.txt |
| pytest | 9.2.0 | backend/requirements-dev.txt |
| httpx2 | 2.18.2 | backend/requirements-dev.txt |
| Python | 3.14 (developed) | setup instructions in README.md |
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
- NM-003: link apps and an app store next. Spotify, Instagram and TikTok are added as links.
- No custom Spotify player, because it needs Spotify Premium.
- NeuroPlan later as a built-in app through its existing API (NM-004, read-only first).
- Early hardware spike on the Dell proposed after NM-003.
- Dev dependencies jsdom, @testing-library/react and @testing-library/dom are used by tests only.
- Weather postponed. Calendar shows the current month only; events are postponed.

## Pending decisions
- Which display: probably a separate monitor, not decided yet. Rotating the Dell itself
  would also rotate its built-in webcam.
- Dell operating system
- Go-ahead for the hardware spike

## Known issues
None recorded

## Next action
Run the checks and try the apps on Windows. After that, the project owner accepts the
milestone and it is committed. Then NM-003 (link apps and app store).

## Last review verdict
APPROVED WITH MINOR ISSUES (NM-002, 2026-12-26). The minor issues were fixed afterwards: missing
tests for midnight rollover, the poll interval, focus after Back and the 12-hour clock; an
unneeded `useMemo`; the Node version; focus after an app crash.
