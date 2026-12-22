import { useEffect, useRef, useState } from 'react'
import { api, stream } from './api.js'

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition

export default function Chat({ onChange }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const [speak, setSpeak] = useState(false)
  const end = useRef(null)

  useEffect(() => { api('/chat').then(setMessages).catch(() => {}) }, [])
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  // Live order tracking: the server pushes a message when a status changes.
  useEffect(() => {
    const abort = new AbortController()
    stream('/orders/events', (o) => {
      setMessages((m) => [...m, { role: 'status', content: `Order ${o.order_id}: ${o.status.replaceAll('_', ' ')}` }])
      onChange()
    }, { signal: abort.signal }).catch(() => {})
    return () => abort.abort()
  }, [])

  // Updates the reply that is currently streaming (the last assistant message).
  const patch = (fn) =>
    setMessages((m) => {
      const i = m.findLastIndex((x) => x.role === 'assistant')
      return m.map((x, j) => (j === i ? fn(x) : x))
    })

  async function send(text) {
    if (!text.trim() || busy) return
    setBusy(true)
    setInput('')
    setMessages((m) => [...m, { role: 'user', content: text }, { role: 'assistant', content: '', trace: [] }])
    try {
      await stream('/chat', (e) => {
        if (e.type === 'text') patch((x) => ({ ...x, content: x.content + e.text }))
        if (e.type === 'tool_call') patch((x) => ({ ...x, trace: [...x.trace, { name: e.name, args: e.args }] }))
        if (e.type === 'tool_result') {
          patch((x) => ({ ...x, trace: x.trace.map((t, i) => (i === x.trace.length - 1 ? { ...t, result: e.result } : t)) }))
          onChange()
        }
        if (e.type === 'done' && speak) {
          speechSynthesis.speak(new SpeechSynthesisUtterance(e.reply.replaceAll('*', '')))
        }
      }, { body: { message: text } })
    } catch (err) {
      patch((x) => ({ ...x, content: err.message }))
    }
    setBusy(false)
    onChange()
  }

  function listen() {
    const r = new Recognition()
    r.lang = 'en-IN'
    r.onresult = (e) => send(e.results[0][0].transcript)
    r.onend = () => setListening(false)
    r.onerror = () => setListening(false)
    setListening(true)
    r.start()
  }

  async function reset() {
    await api('/chat', 'DELETE')
    setMessages([])
    onChange()
  }

  const last = messages.at(-1)

  return (
    <section className="chat card">
      <div className="messages">
        {messages.length === 0 && (
          <p className="muted">Try: “something spicy under ₹300 in 30 minutes, no peanuts”</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            {m.trace?.map((t, j) => (
              <details key={j}>
                <summary>
                  {t.result ? (t.result.ok === false ? '⛔' : '✅') : '⏳'} {t.name}
                  {t.result?.ok === false && ` – ${t.result.error.message}`}
                </summary>
                <pre>{JSON.stringify({ input: t.args, output: t.result }, null, 1)}</pre>
              </details>
            ))}
            {m.content.replaceAll('**', '') || (m.role === 'assistant' && '…')}
          </div>
        ))}
        {!busy && last?.content.includes('Reply **yes**') && (
          <button className="primary" onClick={() => send('yes')}>Yes, place the order</button>
        )}
        <div ref={end} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); send(input) }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="What would you like to eat?" />
        {Recognition && <button type="button" onClick={listen} title="Speak">{listening ? '🔴' : '🎤'}</button>}
        <button type="button" onClick={() => setSpeak(!speak)} title="Read replies aloud">{speak ? '🔊' : '🔇'}</button>
        <button className="primary" disabled={busy}>Send</button>
        <button type="button" onClick={reset} disabled={busy}>New chat</button>
      </form>
    </section>
  )
}
