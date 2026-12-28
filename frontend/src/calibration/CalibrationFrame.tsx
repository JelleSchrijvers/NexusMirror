import type { ComponentPropsWithRef, ReactNode } from 'react'
import { PillButton } from '../components/PillButton/PillButton.tsx'
import styles from './CalibrationFrame.module.css'

// Portrait stacks the text, the visual and the controls. Landscape puts the text
// and the controls in a column and the visual beside them, so nothing overlaps.
export function Frame({
  label,
  title,
  subtitle,
  stage,
  controls,
  corners = false,
}: {
  label?: string
  title: string
  subtitle?: string
  stage?: ReactNode
  controls?: ReactNode
  // The reach dots sit in the screen corners; the text must keep clear of them.
  corners?: boolean
}) {
  return (
    <div className={styles.frame} data-corners={corners || undefined}>
      <div className={styles.text}>
        {label && <p className={styles.label}>{label}</p>}
        <h2 className={styles.title}>{title}</h2>
        {subtitle && <p className={styles.subtitle}>{subtitle}</p>}
      </div>
      {stage && <div className={styles.stage}>{stage}</div>}
      {controls && <div className={styles.controls}>{controls}</div>}
    </div>
  )
}

export function ActionButton({
  primary = false,
  ...buttonProps
}: Omit<ComponentPropsWithRef<'button'>, 'type'> & { primary?: boolean }) {
  return (
    <PillButton
      {...buttonProps}
      emphasis={!primary}
      className={primary ? styles.primaryAction : styles.action}
    />
  )
}
