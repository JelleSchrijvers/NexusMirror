import { useNow } from '../../hooks/useNow.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { dayProgress, isoWeek } from '../../utils/time.ts'
import styles from './DayInfo.module.css'

export function DayInfo() {
  const now = useNow()
  const { showDayProgress } = useSettings().settings
  // Rounded down, so it never claims 100% while the day is still running. The
  // tiny offset absorbs floating-point error (0.29 * 100 is 28.999999999999996).
  const percent = Math.floor(dayProgress(now) * 100 + 1e-9)

  return (
    <>
      {showDayProgress && (
        <p className={styles.passed}>
          <span className={styles.percent}>{percent}%</span>
          <span className={styles.label}>of today has passed</span>
        </p>
      )}
      <p className={styles.week}>Week {isoWeek(now)}</p>
    </>
  )
}
