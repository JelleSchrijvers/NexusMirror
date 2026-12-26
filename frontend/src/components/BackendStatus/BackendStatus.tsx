import type { BackendHealthState } from '../../health/backendHealthContext.ts'
import { useBackendHealth } from '../../health/backendHealthContext.ts'
import styles from './BackendStatus.module.css'

// The text carries the meaning; the dot shape and colour only reinforce it.
const LABELS: Record<BackendHealthState, string> = {
  checking: 'Checking backend…',
  online: 'Backend online',
  offline: 'Backend offline',
}

export function BackendStatus() {
  const { state } = useBackendHealth()

  return (
    <p className={styles.status} role="status" data-state={state}>
      <span className={styles.dot} aria-hidden="true" />
      {LABELS[state]}
    </p>
  )
}
