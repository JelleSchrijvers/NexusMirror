import { BackendStatus } from './components/BackendStatus/BackendStatus.tsx'
import { DayInfo } from './components/DayInfo/DayInfo.tsx'
import { OrbitClock } from './components/OrbitClock/OrbitClock.tsx'
import styles from './App.module.css'

// Holds no state: each child re-renders on its own, so the clock tick does not
// reach BackendStatus.
function App() {
  return (
    <div className={styles.dashboard}>
      <header>
        <h1 className={styles.wordmark}>NexusMirror</h1>
      </header>
      <main>
        <OrbitClock />
        <DayInfo />
      </main>
      <footer>
        <BackendStatus />
      </footer>
    </div>
  )
}

export default App
