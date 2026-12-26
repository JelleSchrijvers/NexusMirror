import type { HealthResponse } from '../types/api.ts'

export const HEALTH_URL = '/api/health'
export const HEALTH_TIMEOUT_MS = 3000

// A status code alone does not prove the answer came from our backend: a proxy
// or another server may reply 200 with HTML or with unrelated JSON.
export function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== 'object' || value === null) {
    return false
  }
  const candidate = value as Record<string, unknown>
  return candidate.status === 'ok' && typeof candidate.version === 'string'
}

export type FetchLike = (url: string, init?: RequestInit) => Promise<Response>

interface FetchHealthOptions {
  signal?: AbortSignal
  timeoutMs?: number
  fetchFn?: FetchLike
}

export async function fetchHealth({
  signal,
  timeoutMs = HEALTH_TIMEOUT_MS,
  // Wrapped so fetch is called as a plain function; calling a detached
  // window.fetch with another `this` throws "Illegal invocation".
  fetchFn = (url, init) => fetch(url, init),
}: FetchHealthOptions = {}): Promise<HealthResponse> {
  const timeout = AbortSignal.timeout(timeoutMs)
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout

  const response = await fetchFn(HEALTH_URL, { cache: 'no-store', signal: combined })
  if (!response.ok) {
    throw new Error(`Health check failed with HTTP ${response.status}`)
  }

  const body: unknown = await response.json()
  if (!isHealthResponse(body)) {
    throw new Error('Health check returned an unexpected response')
  }
  return body
}
