# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Foundation (NM-001): "Orbit" dashboard with local time, weekday and date, a seconds
  ring with a day-progress arc, the percentage of the day passed and the ISO week
  number.
- Foundation (NM-001): backend status indicator, polled every 5 seconds, and a
  `GET /api/health` endpoint in FastAPI.
- Foundation (NM-001): Vite development server that proxies `/api` to the backend,
  and the self-hosted Sora font.
- App platform (NM-002): launcher with a tile per built-in app, and an app window
  with a Back button and Escape support.
- App platform (NM-002): built-in Calendar (current month), System (backend
  connection) and Settings (time format, day progress) apps.
- App platform (NM-002): app registry in `frontend/src/apps/registry.ts`, shared hooks
  `useNow`, `useSettings` and `useBackendHealth`, and the shared `PillButton`.
- App platform (NM-002): per-app error boundary, so an app that fails shows a message
  and the rest of the dashboard keeps running.
- App platform (NM-002): keyboard navigation with Tab, Enter and Escape, with focus
  moved to the app that opens.
- App platform (NM-002): `docs/app-development.md`, a guide to adding a built-in app.
