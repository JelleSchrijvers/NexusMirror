import { useId } from 'react'
import { PillButton } from '../../components/PillButton/PillButton.tsx'
import { useSettings } from '../../settings/settingsContext.ts'
import styles from './SettingsApp.module.css'

interface OptionRowProps {
  label: string
  options: { label: string; selected: boolean; onSelect: () => void }[]
}

function OptionRow({ label, options }: OptionRowProps) {
  const labelId = useId()
  return (
    <div className={styles.row} role="group" aria-labelledby={labelId}>
      <span id={labelId} className={styles.label}>
        {label}
      </span>
      <div className={styles.options}>
        {options.map((option) => (
          <PillButton
            key={option.label}
            selected={option.selected}
            onClick={option.onSelect}
          >
            {option.label}
          </PillButton>
        ))}
      </div>
    </div>
  )
}

export function SettingsApp() {
  const { settings, updateSettings } = useSettings()

  return (
    <div className={styles.content}>
      <OptionRow
        label="Time format"
        options={[
          {
            label: '24-hour',
            selected: settings.timeFormat === '24h',
            onSelect: () => updateSettings({ timeFormat: '24h' }),
          },
          {
            label: '12-hour',
            selected: settings.timeFormat === '12h',
            onSelect: () => updateSettings({ timeFormat: '12h' }),
          },
        ]}
      />
      <OptionRow
        label="Day progress"
        options={[
          {
            label: 'Show',
            selected: settings.showDayProgress,
            onSelect: () => updateSettings({ showDayProgress: true }),
          },
          {
            label: 'Hide',
            selected: !settings.showDayProgress,
            onSelect: () => updateSettings({ showDayProgress: false }),
          },
        ]}
      />
    </div>
  )
}
