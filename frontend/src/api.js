// Empty base = same origin. Works when the backend serves the built app, and
// through the Vite dev proxy. Set VITE_API_URL only for a separate backend host.
const BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

const REACHABILITY_HINT =
  'Cannot reach the backend. Is the API running? If the UI and API are on different hosts, set VITE_API_URL to the API address.'

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${BASE}${path}`, options)
  } catch (err) {
    const error = new Error(`${REACHABILITY_HINT} (${err.message})`)
    error.detail = error.message
    error.status = 0
    throw error
  }
  const text = await response.text()
  let body = null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    body = text
  }
  if (!response.ok) {
    const detail = body?.detail ?? body ?? `HTTP ${response.status}`
    const message = typeof detail === 'string' ? detail : detail.message || 'Request failed'
    const error = new Error(message)
    error.detail = detail
    error.status = response.status
    throw error
  }
  return body
}

export const api = {
  config: () => request('/api/config'),
  list: () => request('/api/invoices'),
  get: (id) => request(`/api/invoices/${id}`),
  upload(file, clerk) {
    const form = new FormData()
    form.append('file', file)
    form.append('clerk', clerk || 'clerk')
    return request('/api/invoices/upload', { method: 'POST', body: form })
  },
  review: (id, body) =>
    request(`/api/invoices/${id}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  approve: (id, body) =>
    request(`/api/invoices/${id}/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  pageUrl: (id, page) => `${BASE}/api/invoices/${id}/pages/${page}`,
  exportUrl: (id, format) => `${BASE}/api/invoices/${id}/export?format=${format}`,
}
