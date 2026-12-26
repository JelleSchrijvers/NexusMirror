import { useId } from 'react'
import type { MirrorApp } from '../types/mirrorApp.ts'
import styles from './Launcher.module.css'

interface LauncherProps {
  apps: readonly MirrorApp[]
  onOpen: (appId: string) => void
}

export function Launcher({ apps, onOpen }: LauncherProps) {
  const titleId = useId()

  return (
    <section className={styles.launcher} aria-labelledby={titleId}>
      <h2 id={titleId} className={styles.title}>
        Apps
      </h2>
      <div className={styles.grid}>
        {apps.map(({ id, name, icon: Icon }) => (
          <button
            key={id}
            type="button"
            className={styles.tile}
            data-app-id={id}
            onClick={() => onOpen(id)}
          >
            <span className={styles.icon}>
              <Icon />
            </span>
            <span className={styles.name}>{name}</span>
          </button>
        ))}
      </div>
    </section>
  )
}
