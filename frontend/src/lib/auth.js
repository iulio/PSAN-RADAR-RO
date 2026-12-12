export function getAuthToken() {
  return sessionStorage.getItem('psan_access_token') || import.meta.env.VITE_AUTH_TOKEN || ''
}

export function authRequest(url, options = {}) {
  const headers = new Headers(options.headers || {})
  const token = getAuthToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  return fetch(url, { ...options, headers })
}
