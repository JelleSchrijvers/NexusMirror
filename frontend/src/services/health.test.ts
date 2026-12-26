import { describe, expect, it } from 'vitest'
import { fetchHealth, isHealthResponse, type FetchLike } from './health.ts'

const okBody = { status: 'ok', version: '0.1.0-dev' }

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

const returning = (response: Response): FetchLike => async () => response

// Node does not keep the process alive for AbortSignal.timeout timers, so a
// test runner can exit before they fire. A ref'd timer holds it open until
// the promise settles.
function keepAliveUntilSettled<T>(promise: Promise<T>): Promise<T> {
  const timer = setTimeout(() => {}, 2000)
  return promise.finally(() => clearTimeout(timer))
}

// Never answers; rejects only when the signal it receives is aborted.
const neverAnswers: FetchLike = (_url, init) =>
  new Promise((_resolve, reject) => {
    init?.signal?.addEventListener('abort', () => reject(init.signal?.reason))
  })

describe('isHealthResponse', () => {
  it('accepts an ok status with a string version', () => {
    expect(isHealthResponse(okBody)).toBe(true)
  })

  it('rejects values that are not objects', () => {
    expect(isHealthResponse(null)).toBe(false)
    expect(isHealthResponse('ok')).toBe(false)
  })

  it('rejects a status other than ok', () => {
    expect(isHealthResponse({ status: 'error', version: '0.1.0-dev' })).toBe(false)
  })

  it('rejects a missing or non-string version', () => {
    expect(isHealthResponse({ status: 'ok' })).toBe(false)
    expect(isHealthResponse({ status: 'ok', version: 1 })).toBe(false)
  })
})

describe('fetchHealth', () => {
  it('resolves with a valid health body', async () => {
    await expect(fetchHealth({ fetchFn: returning(jsonResponse(okBody)) })).resolves.toEqual(okBody)
  })

  it('rejects on a non-OK HTTP status', async () => {
    await expect(fetchHealth({ fetchFn: returning(jsonResponse(okBody, 500)) })).rejects.toThrow()
  })

  it('rejects when a 200 response carries HTML', async () => {
    const html = new Response('<html></html>', {
      status: 200,
      headers: { 'Content-Type': 'text/html' },
    })

    await expect(fetchHealth({ fetchFn: returning(html) })).rejects.toThrow()
  })

  it('rejects when a 200 response carries unrelated JSON', async () => {
    const other = jsonResponse({ status: 'degraded', version: '0.1.0-dev' })

    await expect(fetchHealth({ fetchFn: returning(other) })).rejects.toThrow()
  })

  it('rejects when the network request fails', async () => {
    const fetchFn: FetchLike = async () => {
      throw new TypeError('fetch failed')
    }

    await expect(fetchHealth({ fetchFn })).rejects.toThrow()
  })

  it('rejects when the timeout elapses before an answer', async () => {
    const pending = fetchHealth({ fetchFn: neverAnswers, timeoutMs: 20 })

    await expect(keepAliveUntilSettled(pending)).rejects.toBeDefined()
  })

  it('rejects when the caller aborts the request', async () => {
    const controller = new AbortController()
    const pending = keepAliveUntilSettled(
      fetchHealth({ signal: controller.signal, timeoutMs: 60_000, fetchFn: neverAnswers }),
    )

    controller.abort()

    await expect(pending).rejects.toBeDefined()
  })
})
