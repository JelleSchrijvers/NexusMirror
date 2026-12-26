import { mirrorApps } from './apps/registry.ts'
import { BackendStatus } from './components/BackendStatus/BackendStatus.tsx'
import { DayInfo } from './components/DayInfo/DayInfo.tsx'
import { OrbitClock } from './components/OrbitClock/OrbitClock.tsx'
import { BackendHealthProvider } from './health/BackendHealthProvider.tsx'
import { SettingsProvider } from './settings/SettingsProvider.tsx'
import { MirrorShell } from './shell/MirrorShell.tsx'
import styles from './App.module.css'

// Holds no state: the clock tick stays inside the components that use it, so it
// does not reach BackendStatus.
function App() {
  return (
    <SettingsProvider>
      <BackendHealthProvider>
        <div className={styles.dashboard}>
          <header>
            <h1 className={styles.wordmark}>NexusMirror</h1>
          </header>
          <main>
            <OrbitClock />
            <DayInfo />
            <MirrorShell apps={mirrorApps} />
          </main>
          <footer>
            <BackendStatus />
          </footer>
        </div>
      </BackendHealthProvider>
    </SettingsProvider>
  )
}

export default App
