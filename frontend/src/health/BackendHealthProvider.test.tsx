// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, waitFor } from '@testing-library/react'
import { BackendHealthProvider } from './BackendHealthProvider.tsx'
import { POLL_INTERVAL_MS, useBackendHealth } from './backendHealthContext.ts'

// Shows the health state of one consumer as "state version", for reading in tests.
function Probe({ name }: { name: string }) {
  const health = useBackendHealth()
  return <p data-probe={name}>{`${health.state} ${health.version ?? 'none'}`}</p>
}

function probeText(name: string): string | null | undefined {
  return document.querySelector(`[data-probe="${name}"]`)?.textContent
}

const originalFetch = globalThis.fetch

function replaceFetch(fake: (url: string, init?: RequestInit) => Promise<Response>): void {
  Object.defineProperty(globalThis, 'fetch', { configurable: true, writable: true, value: fake })
}

function healthResponse(): Response {
  return new Response(JSON.stringify({ status: 'ok', version: '0.1.0-dev' }), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('BackendHealthProvider', () => {
  afterEach(() => {
    cleanup()
    vi.useRealTimers()
    replaceFetch(originalFetch)
  })

  it('checks again one interval after the previous check, not earlier', async () => {
    vi.useFakeTimers()
    let calls = 0
    replaceFetch(async () => {
      calls += 1
      return healthResponse()
    })

    // Async act lets the pending fetch promises settle before it returns.
    await act(async () => {
      render(
        <BackendHealthProvider>
          <Probe name="only" />
        </BackendHealthProvider>,
      )
    })
    expect(calls).toBe(1)

    await act(async () => {
      vi.advanceTimersByTime(POLL_INTERVAL_MS - 1)
    })
    expect(calls).toBe(1)

    await act(async () => {
      vi.advanceTimersByTime(1)
    })
    expect(calls).toBe(2)
  })

  it('sends one request for two consumers', async () => {
    let calls = 0
    replaceFetch(async () => {
      calls += 1
      return healthResponse()
    })

    render(
      <BackendHealthProvider>
        <Probe name="first" />
        <Probe name="second" />
      </BackendHealthProvider>,
    )

    await waitFor(() => expect(probeText('second')).toBe('online 0.1.0-dev'))
    expect(probeText('first')).toBe('online 0.1.0-dev')
    expect(calls).toBe(1)
  })

  it('reports offline and no version when the request fails', async () => {
    replaceFetch(async () => {
      throw new TypeError('network down')
    })

    render(
      <BackendHealthProvider>
        <Probe name="only" />
      </BackendHealthProvider>,
    )

    await waitFor(() => expect(probeText('only')).toBe('offline none'))
  })

  it('aborts the pending request when unmounted', () => {
    let requestSignal: AbortSignal | undefined
    replaceFetch(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          requestSignal = init?.signal ?? undefined
          requestSignal?.addEventListener('abort', () => reject(new Error('aborted')))
        }),
    )

    const { unmount } = render(
      <BackendHealthProvider>
        <Probe name="only" />
      </BackendHealthProvider>,
    )
    expect(requestSignal?.aborted).toBe(false)

    unmount()
    expect(requestSignal?.aborted).toBe(true)
  })
})
