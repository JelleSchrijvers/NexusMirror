import { useId } from 'react'
import { PillButton } from '../../components/PillButton/PillButton.tsx'
import { useHandControl } from '../../hand/handControlContext.ts'
import { useSettings } from '../../settings/settingsContext.ts'
import { calibrationText } from './calibrationText.ts'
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
    // Leave it out for a plain action instead of a toggle.
    selected?: boolean
    disabled?: boolean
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
            disabled={option.disabled}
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
  const { connection, tracking, calibration, startCalibration } = useHandControl()
  const { handControl, handCount } = settings
  const handOption = (count: 1 | 2) => ({
    selected: handControl && handCount === count,
    onSelect: () => updateSettings({ handControl: true, handCount: count }),
  })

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
        note={handControl ? handStatusText(connection, tracking) : null}
        size="small"
        options={[
          {
            label: 'Off',
            selected: !handControl,
            onSelect: () => updateSettings({ handControl: false }),
          },
          { label: '1 hand', ...handOption(1) },
          { label: '2 hands', ...handOption(2) },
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
      <OptionRow
        label="Calibration"
        note={calibrationText(calibration.info)}
        size="small"
        options={[
          {
            label: 'Calibrate',
            disabled: tracking.state !== 'active',
            onSelect: startCalibration,
          },
        ]}
      />
    </div>
  )
}
