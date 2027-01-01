import axios from 'axios'

const TOKEN_KEY = 'medipredict_token'

// sessionStorage is cleared when the tab is closed. The token expires after 60 minutes.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

// In development Vite forwards /api to the backend on port 8000 (see vite.config.js).
export const api = axios.create({ baseURL: '/api', timeout: 30000 })

api.interceptors.request.use((config) => {
  const token = tokenStore.get()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

let onUnauthorized = null
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url || ''
    if (error.response?.status === 401 && !url.includes('/auth/login') && onUnauthorized) {
      onUnauthorized()
    }
    return Promise.reject(error)
  },
)

export function errorMessage(error) {
  const detail = error?.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length) return detail.map((d) => d.msg).join('; ')
  if (error?.code === 'ECONNABORTED') return 'The server took too long to respond. Please try again.'
  if (!error?.response) return 'Cannot reach the server. Is the backend running on port 8000?'
  return 'Something went wrong. Please try again.'
}
