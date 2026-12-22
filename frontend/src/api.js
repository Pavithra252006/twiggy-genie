export const token = {
  get: () => localStorage.getItem('token'),
  set: (t) => (t ? localStorage.setItem('token', t) : localStorage.removeItem('token')),
}

async function request(path, options = {}) {
  const res = await fetch('/api' + path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token.get() && { Authorization: `Bearer ${token.get()}` }),
    },
  })
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail
    const message = detail?.message || (typeof detail === 'string' ? detail : 'Please check your details')
    throw Object.assign(new Error(message), { status: res.status })
  }
  return res
}

export const api = async (path, method = 'GET', body) =>
  (await request(path, { method, body: body && JSON.stringify(body) })).json()

// Server-sent events read with fetch, because EventSource cannot send a bearer token.
export async function stream(path, onEvent, { body, signal } = {}) {
  const res = await request(path, { method: body ? 'POST' : 'GET', body: body && JSON.stringify(body), signal })
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop()
    for (const part of parts) if (part.startsWith('data: ')) onEvent(JSON.parse(part.slice(6)))
  }
}
