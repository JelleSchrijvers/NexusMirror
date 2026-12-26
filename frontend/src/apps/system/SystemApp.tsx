import { useBackendHealth } from '../../health/backendHealthContext.ts'
import type { HandConnection } from '../../hand/handControlContext.ts'
import { useHandControl } from '../../hand/handControlContext.ts'
import type { TrackingStatus } from '../../types/tracking.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { formatCheckTime } from './formatCheckTime.ts'
import styles from './SystemApp.module.css'

const STATE_LABELS = {
  checking: 'Checking…',
  online: 'Online',
  offline: 'Offline',
} as const

// A dropped connection is an error even though the page retries on its own.
function handLabel(connection: HandConnection, tracking: TrackingStatus): string {
  switch (connection) {
    case 'off':
      return 'Off'
    case 'connecting':
      return 'Connecting…'
    case 'lost':
      return 'Error'
    case 'connected':
      break
  }
  switch (tracking.state) {
    case 'active':
      return 'On'
    case 'error':
      return 'Error'
    case 'off':
    case 'starting':
      return 'Connecting…'
  }
}

export function SystemApp() {
  const health = useBackendHealth()
  const { settings } = useSettings()
  const { connection, tracking } = useHandControl()
  const hand = handLabel(connection, tracking)

  return (
    <dl className={styles.list}>
      <div className={styles.row}>
        <dt className={styles.label}>Backend</dt>
        <dd
          className={
            health.state === 'offline'
              ? `${styles.value} ${styles.offline}`
              : styles.value
          }
        >
          {STATE_LABELS[health.state]}
        </dd>
      </div>
      <div className={styles.row}>
        <dt className={styles.label}>Backend version</dt>
        <dd className={styles.value}>{health.version ?? 'Unknown'}</dd>
      </div>
      <div className={styles.row}>
        <dt className={styles.label}>Last check</dt>
        <dd className={styles.value}>
          {health.lastChecked
            ? formatCheckTime(health.lastChecked, settings.timeFormat)
            : 'Not yet'}
        </dd>
      </div>
      <div className={styles.row}>
        <dt className={styles.label}>Hand control</dt>
        <dd
          className={
            hand === 'Error' ? `${styles.value} ${styles.offline}` : styles.value
          }
        >
          {hand}
        </dd>
      </div>
    </dl>
  )
}
