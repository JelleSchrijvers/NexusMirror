import { memo } from 'react'
import { useNow } from '../../hooks/useNow.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { arcPath } from '../../utils/ring.ts'
import {
  dayProgress,
  formatDayMonth,
  formatDayPeriod,
  formatTime,
  formatWeekday,
} from '../../utils/time.ts'
import styles from './OrbitClock.module.css'

const DAY_RING_RADIUS = 344
const TICK_OUTER_Y = -322

// Constant geometry, built once: one tick per second of a minute.
const TICKS = Array.from({ length: 60 }, (_, second) => ({
  second,
  innerY: second % 5 === 0 ? -290 : -304,
  major: second % 5 === 0,
  rotate: `rotate(${second * 6})`,
}))

type TickState = 'passed' | 'current' | 'upcoming'

interface TickProps {
  innerY: number
  major: boolean
  rotate: string
  state: TickState
}

// Memoised so that only the ticks that change state are re-rendered each second.
const Tick = memo(function Tick({ innerY, major, rotate, state }: TickProps) {
  return (
    <line
      className={styles.tick}
      data-major={major || undefined}
      data-state={state}
      y1={innerY}
      y2={TICK_OUTER_Y}
      transform={rotate}
    />
  )
})

function tickState(second: number, currentSecond: number): TickState {
  if (second === currentSecond) {
    return 'current'
  }
  return second < currentSecond ? 'passed' : 'upcoming'
}

export function OrbitClock() {
  const now = useNow()
  const { timeFormat } = useSettings().settings
  const currentSecond = now.getSeconds()

  return (
    <section className={styles.clock} aria-label="Clock">
      <svg className={styles.ring} viewBox="-360 -360 720 720" aria-hidden="true">
        <circle className={styles.track} r={DAY_RING_RADIUS} />
        <path className={styles.day} d={arcPath(dayProgress(now), DAY_RING_RADIUS)} />
        {TICKS.map((tick) => (
          <Tick
            key={tick.second}
            innerY={tick.innerY}
            major={tick.major}
            rotate={tick.rotate}
            state={tickState(tick.second, currentSecond)}
          />
        ))}
      </svg>
      <div className={styles.readout}>
        <p className={styles.weekday}>{formatWeekday(now)}</p>
        <div className={styles.timeRow}>
          <time className={styles.time} dateTime={now.toISOString()}>
            {formatTime(now, timeFormat)}
          </time>
          {timeFormat === '12h' && (
            <span className={styles.period}>{formatDayPeriod(now)}</span>
          )}
        </div>
        <p className={styles.date}>{formatDayMonth(now)}</p>
      </div>
    </section>
  )
}
