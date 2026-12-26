import type { ErrorInfo, ReactNode } from 'react'
import { Component, createRef } from 'react'
import styles from './AppWindow.module.css'

interface AppErrorBoundaryProps {
  appId: string
  children: ReactNode
}

// A class because React has no hook for catching render errors. Remounting it
// (leaving the app, or a new `key`) is what gives an app a fresh start.
export class AppErrorBoundary extends Component<
  AppErrorBoundaryProps,
  { failed: boolean }
> {
  state = { failed: false }
  private readonly messageRef = createRef<HTMLDivElement>()

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown, info: ErrorInfo) {
    console.error(`App "${this.props.appId}" stopped`, error, info.componentStack)
    // The control that had focus is gone, which would drop focus to the page.
    if (document.activeElement === document.body) {
      this.messageRef.current?.focus()
    }
  }

  render() {
    if (!this.state.failed) {
      return this.props.children
    }
    return (
      <div ref={this.messageRef} className={styles.message} role="alert" tabIndex={-1}>
        <p className={styles.messageTitle}>This app stopped</p>
        <p className={styles.messageLine}>Go back and open it again to restart it.</p>
      </div>
    )
  }
}
