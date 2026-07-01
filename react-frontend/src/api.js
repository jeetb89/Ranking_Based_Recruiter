const BASE  = import.meta.env.VITE_API_BASE_URL || ''
const KEY   = import.meta.env.VITE_API_KEY      || ''

const AUTH  = KEY ? { Authorization: `Bearer ${KEY}` } : {}

export async function apiFetch(path, options = {}) {
  const { headers = {}, ...rest } = options
  const res = await fetch(`${BASE}${path}`, {
    ...rest,
    headers: { ...AUTH, ...headers },
  })
  return res
}
