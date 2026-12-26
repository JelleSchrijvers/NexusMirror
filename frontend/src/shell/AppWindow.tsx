import type { ReactNode } from 'react'
import { useId } from 'react'
import { PillButton } from '../components/PillButton/PillButton.tsx'
import type { MirrorApp } from '../types/mirrorApp.ts'
import { AppErrorBoundary } from './AppErrorBoundary.tsx'
import styles from './AppWindow.module.css'

function AppContent({ app }: { app: MirrorApp }): ReactNode {
  switch (app.kind) {
    case 'builtin': {
      const Component = app.component
      return <Component />
    }
    case 'link':
      return <p className={styles.message}>Link apps are not supported yet.</p>
    default:
      // Fails to compile when a new kind of app is not handled above.
      return app satisfies never
  }
}

export function AppWindow({ app, onBack }: { app: MirrorApp; onBack: () => void }) {
  const titleId = useId()

  return (
    <section className={styles.window} aria-labelledby={titleId}>
      <header className={styles.header}>
        {/* Focusable from script, so opening an app announces its name. */}
        <h2 id={titleId} className={styles.title} tabIndex={-1}>
          {app.name}
        </h2>
        <PillButton size="small" onClick={onBack}>
          Back
        </PillButton>
      </header>
      <div className={styles.content}>
        <AppErrorBoundary key={app.id} appId={app.id}>
          <AppContent app={app} />
        </AppErrorBoundary>
      </div>
    </section>
  )
}
