import { useBackendHealth } from '../../health/backendHealthContext.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { formatCheckTime } from './formatCheckTime.ts'
import styles from './SystemApp.module.css'

const STATE_LABELS = {
  checking: 'Checking…',
  online: 'Online',
  offline: 'Offline',
} as const

export function SystemApp() {
  const health = useBackendHealth()
  const { settings } = useSettings()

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
    </dl>
  )
}
