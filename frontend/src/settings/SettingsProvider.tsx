import type { ReactNode } from 'react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import type { Settings } from './settings.ts'
import { loadSettings, saveSettings } from './settings.ts'
import { SettingsContext } from './settingsContext.ts'

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(loadSettings)

  useEffect(() => saveSettings(settings), [settings])

  const updateSettings = useCallback((patch: Partial<Settings>) => {
    setSettings((current) => ({ ...current, ...patch }))
  }, [])

  const value = useMemo(
    () => ({ settings, updateSettings }),
    [settings, updateSettings],
  )

  return <SettingsContext value={value}>{children}</SettingsContext>
}
