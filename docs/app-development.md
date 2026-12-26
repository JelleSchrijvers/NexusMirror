# Developing an app

NexusMirror apps are built into the frontend. This guide explains what an app is,
how to add one, and which rules to follow.

## What an app is

An app is a React component in its own folder under `frontend/src/apps/<id>/`,
registered in `frontend/src/apps/registry.ts`. The shell (`frontend/src/shell/`)
lists registered apps in the launcher, opens the chosen app in the free area under
the clock, and adds a Back button.

`frontend/src/types/mirrorApp.ts` defines two kinds of app:

- `builtin`: a component in this repository. This is the only kind that works today.
- `link`: an external URL. The type exists, but link apps are not usable until
  a later milestone. Until then the shell shows "Link apps are not supported yet."

Apps are compiled into the frontend. Nothing is downloaded or loaded at runtime.

## Add an app

The example adds a "Hello" app that shows the current time and one toggle button.
It needs four new files and two small edits in `registry.ts`.

1. Create the folder `frontend/src/apps/hello/` and add these files.

`frontend/src/apps/hello/index.ts`:

```ts
import type { MirrorApp } from '../../types/mirrorApp.ts'
import { HelloApp } from './HelloApp.tsx'
import { HelloIcon } from './HelloIcon.tsx'

export const helloApp: MirrorApp = {
  kind: 'builtin',
  id: 'hello',
  name: 'Hello',
  description: 'Greets you with the current time.',
  version: '0.1.0',
  icon: HelloIcon,
  component: HelloApp,
}
```

`frontend/src/apps/hello/HelloIcon.tsx`:

```tsx
export function HelloIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      width="100%"
      height="100%"
      fill="none"
      stroke="currentColor"
      strokeWidth={3}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx={32} cy={32} r={24} />
      <path d="M22 36c4 5 16 5 20 0" />
    </svg>
  )
}
```

`frontend/src/apps/hello/HelloApp.tsx`:

```tsx
import { useState } from 'react'
import { PillButton } from '../../components/PillButton/PillButton.tsx'
import { useNow } from '../../hooks/useNow.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { formatTime } from '../../utils/time.ts'
import styles from './HelloApp.module.css'

export function HelloApp() {
  const now = useNow()
  const { settings } = useSettings()
  const [friendly, setFriendly] = useState(false)

  return (
    <div className={styles.content}>
      <p className={styles.message}>{friendly ? 'Hello, mirror!' : 'Good to see you.'}</p>
      <time className={styles.time} dateTime={now.toISOString()}>
        {formatTime(now, settings.timeFormat)}
      </time>
      <PillButton selected={friendly} onClick={() => setFriendly((value) => !value)}>
        Friendly
      </PillButton>
    </div>
  )
}
```

`frontend/src/apps/hello/HelloApp.module.css`:

```css
/* Measured in --a, the app unit (see index.css). */
.content {
  box-sizing: border-box;
  width: 100%;
  height: calc(494 * var(--a));
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: calc(32 * var(--a));
}

.message {
  margin: 0;
  font-size: max(11px, calc(44 * var(--a)));
  font-weight: 300;
}

.time {
  font-size: calc(120 * var(--a));
  line-height: 1;
}
```

2. Register the app in `frontend/src/apps/registry.ts`. Add the import, then add
   `helloApp` to the array. The array order is the order of the launcher tiles.

```ts
import { helloApp } from './hello/index.ts'

export const mirrorApps: readonly MirrorApp[] = [calendarApp, systemApp, settingsApp, helloApp]
```

3. Start the dashboard (`npm run dev` in `frontend`, see the README), press
   Apps, then Hello.

What the fields mean:

- `kind: 'builtin'` tells the shell that `component` is part of this repository.
- `id` must be unique. The shell uses it for React keys, focus and `data-app-id`.
- `name` is the title and the launcher label.
- `icon` is a component. The launcher gives it an 84 x 84 unit box, so use a
  `viewBox` with `width="100%"` and `height="100%"`.
- `description` and `version` are stored for later use. The shell does not show
  them yet.

## Layout: the content box

Size your app in `--a`, the app unit. The shell sets it, and the app's own root
should fill the content box:

- The content box is **920 x 494 units**. In portrait, the free area under the clock
  is 920 units wide. Subtracting the 72-unit header and the 24-unit gap from the
  590-unit height leaves 494 units.
- Write every size as `calc(n * var(--a))`, as in the example. A plain `px` value
  does not scale with the screen. In landscape the shell sets `--a` to 0.8 of the
  landscape unit, so the same numbers still fit in the panel that covers the clock.
- Use `max(11px, calc(n * var(--a)))` for text, the same minimum the shared
  components use.
- Keep focus rings inside the box. The content box has 10 units of padding for
  that reason.

## Shared code

| Import | What it gives | Notes |
|---|---|---|
| `useNow()` from `hooks/useNow.ts` | A `Date` that updates once per second | Use it for anything time-based. Do not start your own clock timer. |
| `useSettings()` from `settings/settingsContext.ts` | `{ settings, updateSettings }` | `settings.timeFormat` is `'24h'` or `'12h'`; `settings.showDayProgress` is a boolean. A new setting needs a type, a default and a parser in `settings/settings.ts`. |
| `useBackendHealth()` from `health/backendHealthContext.ts` | `{ state, version, lastChecked }` | `state` is `'checking'`, `'online'` or `'offline'`. Read only. |
| `PillButton` from `components/PillButton/PillButton.tsx` | A `<button type="button">` | `selected` makes it a toggle (`aria-pressed`). Also `size="small"` and `emphasis`. |

All three hooks work in every app without extra setup; `App.tsx` provides the shared state.

## Rules

- **No fetch loops.** Do not poll the backend. `BackendHealthProvider` is the only
  poll loop, and it checks `/api/health` every 5 seconds. Read its result with
  `useBackendHealth()`. Any other request should follow a user action.
- **Clean up effects.** Stop every `setTimeout`, `setInterval`, event listener and
  `AbortController` you start in `useEffect` in the function it returns. See
  `hooks/useNow.ts`. React's StrictMode mounts effects twice in development, so a
  missing cleanup shows up as a duplicate timer.
- **Black background.** Do not set a background colour on your app. The shell is
  `#000` because black emits no light, so the mirror stays reflective there. Use
  the colour variables from `index.css` for text and accents.
- **Real buttons.** Make everything clickable a `<button>` (or `PillButton`), so Tab
  and Enter work without extra code.
- **Text, not colour alone.** Show every state as text as well as colour. The System
  app shows "Offline" in words, and only adds the warning colour on top.

## Errors: what the error boundary catches

`AppErrorBoundary` wraps every app (`frontend/src/shell/AppErrorBoundary.tsx`). If
your app throws while rendering, or in an effect, the shell shows "This app
stopped" with "Go back and open it again to restart it." The rest of the dashboard
keeps running. Going back and opening the app again starts it fresh.

The boundary does **not** catch:

- errors in event handlers, for example an `onClick` that throws
- errors in `setTimeout` or `setInterval` callbacks
- errors in async code, such as a failed `fetch` or a rejected promise. Handle these
  with `try`/`catch` and show a message in the app.
- endless loops. A `while` loop that never ends in your code freezes the page
  instead of throwing an error.
- errors in the shell itself

Handle these cases in your own code, and keep render code free of loops that might
not end.

## Testing an app

- **Pure logic.** Put calculations in a plain `.ts` file beside the component, as
  `apps/calendar/monthGrid.ts` does, and test it in a `*.test.ts` file. `npm test`
  runs every `*.test.ts` and `*.test.tsx` file under `src`.
- **Components.** `@testing-library/react`, `@testing-library/dom` and `jsdom` are
  dev dependencies. The Vitest configuration does not set a DOM environment, so
  start a component test file with `// @vitest-environment jsdom`.
- **Checks.** Run these in `frontend`: `npm run typecheck`, `npm run lint`,
  `npm test` and `npm run build`.
- **Manual check.** Run the backend and `npm run dev`, then open
  http://localhost:5173. Check the app in portrait (1080 x 1920) and landscape
  (1366 x 768), with the backend running and stopped, and using only Tab, Enter and
  Escape.
