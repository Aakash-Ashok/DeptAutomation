import axios from 'axios'

const api = axios.create({ baseURL: '/api' })

const tokens = {
  get access() { return localStorage.getItem('access') },
  get refresh() { return localStorage.getItem('refresh') },
  set(access, refresh) {
    localStorage.setItem('access', access)
    if (refresh) localStorage.setItem('refresh', refresh)
  },
  clear() {
    localStorage.removeItem('access')
    localStorage.removeItem('refresh')
  },
}

api.interceptors.request.use((config) => {
  if (tokens.access) config.headers.Authorization = `Bearer ${tokens.access}`
  return config
})

let refreshing = null
api.interceptors.response.use(
  (r) => r,
  async (error) => {
    const original = error.config
    if (error.response?.status === 401 && tokens.refresh && !original._retry && !original.url.includes('/auth/')) {
      original._retry = true
      try {
        refreshing ??= axios.post('/api/auth/refresh/', { refresh: tokens.refresh })
        const { data } = await refreshing
        tokens.set(data.access, data.refresh)
        original.headers.Authorization = `Bearer ${data.access}`
        return api(original)
      } catch {
        tokens.clear()
        window.location.href = '/login'
      } finally {
        refreshing = null
      }
    }
    return Promise.reject(error)
  },
)

/** Turn a DRF error response into a readable message. */
export function errorMessage(err) {
  const data = err?.response?.data
  if (!data) return err?.message || 'Something went wrong.'
  if (typeof data === 'string') return data.slice(0, 200)
  if (Array.isArray(data)) return data.join(' ') || 'Something went wrong.'
  if (data.detail) return data.detail
  const parts = []
  for (const [k, v] of Object.entries(data)) {
    const msg = Array.isArray(v) ? v.join(' ') : typeof v === 'object' ? JSON.stringify(v) : v
    parts.push(k === 'non_field_errors' ? msg : `${k}: ${msg}`)
  }
  return parts.join(' ') || 'Something went wrong.'
}

/** Download a file from an authenticated endpoint. */
export async function download(url, filename) {
  const res = await api.get(url, { responseType: 'blob' })
  const href = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = href
  a.download = filename
  a.click()
  URL.revokeObjectURL(href)
}

export { tokens }
export default api
