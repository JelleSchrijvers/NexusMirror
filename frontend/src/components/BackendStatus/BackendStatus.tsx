import type { BackendHealth } from '../../hooks/useBackendHealth.ts'
import { useBackendHealth } from '../../hooks/useBackendHealth.ts'
import styles from './BackendStatus.module.css'

// The text carries the meaning; the dot shape and colour only reinforce it.
const LABELS: Record<BackendHealth, string> = {
  checking: 'Checking backend…',
  online: 'Backend online',
  offline: 'Backend offline',
}

export function BackendStatus() {
  const health = useBackendHealth()

  return (
    <p className={styles.status} role="status" data-state={health}>
      <span className={styles.dot} aria-hidden="true" />
      {LABELS[health]}
    </p>
  )
}
