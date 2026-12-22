import { useEffect, useState } from 'react'
import { api, token } from './api.js'
import Chat from './Chat.jsx'
import Side from './Side.jsx'
import ProfileForm from './ProfileForm.jsx'

export default function App() {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(token.get()))
  const [editing, setEditing] = useState(false)
  const [version, setVersion] = useState(0) // bumped whenever cart or orders may have changed

  useEffect(() => {
    if (!token.get()) return
    api('/me')
      .then(setUser)
      .catch((e) => e.status === 401 && token.set(null))
      .finally(() => setLoading(false))
  }, [])

  const logout = () => {
    token.set(null)
    setUser(null)
  }

  if (loading) return <p className="center">Loading…</p>
  if (!user) return <ProfileForm onDone={setUser} />

  return (
    <div className="app">
      <header>
        <strong>🧞 Twiggy Genie</strong>
        <span>{user.city} · {user.diet}{user.allergens.length > 0 && ` · no ${user.allergens.join(', ')}`}</span>
        <button onClick={() => setEditing(true)}>Profile</button>
        <button onClick={logout}>Log out</button>
      </header>
      {editing ? (
        <ProfileForm
          user={user}
          onDone={(u) => { setUser(u); setEditing(false); setVersion((v) => v + 1) }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <main>
          <Chat onChange={() => setVersion((v) => v + 1)} />
          <Side version={version} onChange={() => setVersion((v) => v + 1)} />
        </main>
      )}
    </div>
  )
}
