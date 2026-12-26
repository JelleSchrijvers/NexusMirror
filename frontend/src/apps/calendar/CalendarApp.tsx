import { useNow } from '../../hooks/useNow.ts'
import styles from './CalendarApp.module.css'
import { formatMonth, monthGrid, WEEKDAY_LABELS } from './monthGrid.ts'

export function CalendarApp() {
  const now = useNow()
  const today = now.getDate()
  const weeks = monthGrid(now)

  return (
    <table className={styles.calendar}>
      <caption className={styles.caption}>{formatMonth(now)}</caption>
      <thead>
        <tr>
          {WEEKDAY_LABELS.map((label) => (
            <th key={label} scope="col" className={styles.weekday}>
              {label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {weeks.map((week, rowIndex) => (
          <tr key={rowIndex}>
            {week.map((day, columnIndex) => {
              const isToday = day === today
              return (
                <td
                  key={columnIndex}
                  className={styles.day}
                  aria-current={isToday ? 'date' : undefined}
                >
                  {day !== null && (
                    <span className={isToday ? styles.today : undefined}>{day}</span>
                  )}
                </td>
              )
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
