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
- Hand control (NM-003): WebSocket endpoint `/ws/tracking` with the first message
  protocol, carrying `tracking.status`, `hand.pointer` and `hand.click` from the backend,
  and `tracking.start` and `tracking.stop` from the browser. Protocol v2 replaces it (NM-004).
- Hand control (NM-003): webcam tracking with the MediaPipe Hand Landmarker (one hand at
  first; two hands in NM-004),
  a configurable processing rate, and status messages for camera and model errors.
- Hand control (NM-003): open-hand pointer with smoothing, and a pinch click with
  hysteresis and guards against accidental clicks. Details in `docs/gestures.md`.
- Hand control (NM-003): Settings options for Hand control (On or Off) and the camera
  (0 to 3), with a status line under the label.
- Hand control (NM-003): simulator source (`NEXUSMIRROR_TRACKING_SOURCE=simulator`) to
  test the pointer without a camera.
- Hand control (NM-003): environment variables `NEXUSMIRROR_TRACKING_SOURCE`,
  `NEXUSMIRROR_MODEL_PATH`, `NEXUSMIRROR_TRACKING_FPS` and
  `NEXUSMIRROR_DETECTION_CONFIDENCE`.
- Hand control (NM-003): `backend/tools/measure_tracking.py`, which lists cameras
  (`--list`) and measures processing speed, pinch ratios and false detections.
- Hand control (NM-003): `docs/gestures.md`, the pipeline, coordinate system, pinch
  thresholds, guards, the message protocol and tuning guide.
- Hand control (NM-003): `mediapipe` pinned to 0.10.32 in `backend/requirements.txt`.
  Newer builds contain a usage uploader, according to the comment in that file.
- Hand control (NM-004): two hands. Each hand has its own pointer, pinch and click. The
  left hand is shown with a cyan ring and the right hand with an amber ring.
- Hand control (NM-004): calibration run from Settings > Calibration > Calibrate, in four
  steps: hands, reach (four dots), pinch (five per hand) and a check with eight test
  buttons. The result can be saved, redone or cancelled.
- Hand control (NM-004): calibrated values are saved per camera in
  `backend/data/calibration.json` (or `NEXUSMIRROR_CALIBRATION_PATH`). They cover the
  active zone, smoothing, each hand's pinch thresholds and pinch quality, and the
  left/right label setting. The file is gitignored. Simulator calibrations stay in memory.
- Hand control (NM-004): message protocol v2 with `calibration.progress`,
  `calibration.ended` and `calibration.info` from the backend, and `calibration.start`,
  `calibration.redo`, `calibration.save` and `calibration.cancel` from the browser.
- Hand control (NM-004): automated tests for calibration, the pinch and pointer logic,
  hand assignment, the message types and the calibration screens. Their results are in
  `docs/PROJECT_STATE.md`.

### Changed

- Hand control (NM-004): the message protocol is v2 (`"v": 2`). The frontend ignores
  messages with another version, so a page built for v1 ignores v2 messages.
- Hand control (NM-004): Settings for Hand control offers Off, 1 hand and 2 hands, where
  NM-003 offered only On and Off.
- Hand control (NM-004): the pinch thresholds and the active zone are no longer fixed
  for everyone. Without a calibration they keep the NM-003 defaults.

### Security

- Hand control WebSocket accepts only connections whose origin is localhost, so a web
  page cannot start the camera. The backend is meant to listen on `127.0.0.1` only.
