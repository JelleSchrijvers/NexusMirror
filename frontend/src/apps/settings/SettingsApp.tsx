import { useId } from 'react'
import { PillButton } from '../../components/PillButton/PillButton.tsx'
import { useHandControl } from '../../hand/handControlContext.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { handStatusText } from './handStatusText.ts'
import styles from './SettingsApp.module.css'

interface OptionRowProps {
  label: string
  // Shown under the label. Omit it for rows that have nothing to report.
  note?: string | null
  size?: 'normal' | 'small'
  options: {
    label: string
    ariaLabel?: string
    selected: boolean
    onSelect: () => void
  }[]
}

function OptionRow({ label, note, size = 'normal', options }: OptionRowProps) {
  const labelId = useId()
  return (
    <div className={styles.row} role="group" aria-labelledby={labelId}>
      <div className={styles.labelGroup}>
        <span id={labelId} className={styles.label}>
          {label}
        </span>
        {note && (
          <p role="status" className={styles.note}>
            {note}
          </p>
        )}
      </div>
      <div className={styles.options}>
        {options.map((option) => (
          <PillButton
            key={option.label}
            size={size}
            aria-label={option.ariaLabel}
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
  const { connection, tracking } = useHandControl()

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
      <OptionRow
        label="Hand control"
        note={
          settings.handControl ? handStatusText(connection, tracking) : null
        }
        size="small"
        options={[
          {
            label: 'Off',
            selected: !settings.handControl,
            onSelect: () => updateSettings({ handControl: false }),
          },
          {
            label: 'On',
            selected: settings.handControl,
            onSelect: () => updateSettings({ handControl: true }),
          },
        ]}
      />
      <OptionRow
        label="Camera"
        size="small"
        options={[0, 1, 2, 3].map((index) => ({
          label: String(index),
          ariaLabel: `Camera ${index}`,
          selected: settings.cameraIndex === index,
          onSelect: () => updateSettings({ cameraIndex: index }),
        }))}
      />
    </div>
  )
}
