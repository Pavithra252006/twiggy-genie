import { useState } from 'react'
import { api, token } from './api.js'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const DIETS = ['veg', 'jain', 'eggetarian', 'nonveg']
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'egg', 'soy', 'shellfish']

// Used for sign up, log in and (when `user` is given) editing the profile.
export default function ProfileForm({ user, onDone, onCancel }) {
  const [mode, setMode] = useState('login')
  const [form, setForm] = useState(
    user || { email: '', password: '', name: '', city: 'Bengaluru', diet: 'veg', allergens: [], budget: 500, address: '' },
  )
  const [error, setError] = useState('')
  const signingUp = mode === 'signup'
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })
  const toggle = (a) => () =>
    setForm({ ...form, allergens: form.allergens.includes(a) ? form.allergens.filter((x) => x !== a) : [...form.allergens, a] })

  async function submit(e) {
    e.preventDefault()
    setError('')
    const body = { ...form, budget: Number(form.budget) }
    try {
      if (user) return onDone(await api('/me', 'PUT', body))
      const res = await api(`/auth/${mode}`, 'POST', body)
      token.set(res.token)
      onDone(res.user)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <form className="card profile" onSubmit={submit}>
      <h2>{user ? 'Your profile' : '🧞 Twiggy Genie'}</h2>
      {!user && (
        <>
          <input type="email" placeholder="Email" value={form.email} onChange={set('email')} required />
          <input type="password" placeholder="Password (8+ characters)" value={form.password} onChange={set('password')} minLength={8} required />
        </>
      )}
      {(signingUp || user) && (
        <>
          {!user && <input placeholder="Name" value={form.name} onChange={set('name')} required />}
          <input placeholder="Delivery address" value={form.address} onChange={set('address')} />
          <label>City <select value={form.city} onChange={set('city')}>{CITIES.map((c) => <option key={c}>{c}</option>)}</select></label>
          <label>Diet <select value={form.diet} onChange={set('diet')}>{DIETS.map((d) => <option key={d}>{d}</option>)}</select></label>
          <label>Default budget ₹ <input type="number" min="0" value={form.budget} onChange={set('budget')} /></label>
          <fieldset>
            <legend>Allergies</legend>
            {ALLERGENS.map((a) => (
              <label key={a}><input type="checkbox" checked={form.allergens.includes(a)} onChange={toggle(a)} /> {a.replace('_', ' ')}</label>
            ))}
          </fieldset>
        </>
      )}
      {error && <p className="error">{error}</p>}
      <button className="primary">{user ? 'Save' : signingUp ? 'Create account' : 'Log in'}</button>
      {user ? (
        <button type="button" onClick={onCancel}>Cancel</button>
      ) : (
        <button type="button" onClick={() => setMode(signingUp ? 'login' : 'signup')}>
          {signingUp ? 'I have an account' : 'Create an account'}
        </button>
      )}
    </form>
  )
}
