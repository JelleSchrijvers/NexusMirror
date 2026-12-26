import type { ComponentPropsWithRef } from 'react'
import styles from './PillButton.module.css'

type PillButtonProps = Omit<ComponentPropsWithRef<'button'>, 'type'> & {
  // Makes this a toggle button. Leave it out for a plain action.
  selected?: boolean
  size?: 'normal' | 'small'
  emphasis?: boolean
}

export function PillButton({
  selected,
  size = 'normal',
  emphasis = false,
  className,
  ...buttonProps
}: PillButtonProps) {
  return (
    <button
      {...buttonProps}
      {...(selected !== undefined && { 'aria-pressed': selected })}
      type="button"
      className={className ? `${styles.pill} ${className}` : styles.pill}
      data-size={size}
      data-emphasis={emphasis || undefined}
    />
  )
}
