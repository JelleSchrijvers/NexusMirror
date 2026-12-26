// Must stay in sync with HealthResponse in backend/app/schemas/health.py.
export interface HealthResponse {
  status: 'ok'
  version: string
}
