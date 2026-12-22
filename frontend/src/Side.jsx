import { useEffect, useState } from 'react'
import { api } from './api.js'

export default function Side({ version, onChange }) {
  const [cart, setCart] = useState({ items: [] })
  const [orders, setOrders] = useState([])
  const [error, setError] = useState('')

  useEffect(() => {
    api('/cart').then(setCart).catch(() => {})
    api('/orders').then(setOrders).catch(() => {})
  }, [version])

  async function act(path, body) {
    setError('')
    try {
      await api(path, 'POST', body)
    } catch (e) {
      setError(e.message)
    }
    onChange()
  }
  const setQuantity = (dish_id, quantity) => act('/cart/items', { dish_id, quantity, mode: 'set' })

  return (
    <aside>
      <section className="card">
        <h3>Cart</h3>
        {cart.items.length === 0 && <p className="muted">Empty</p>}
        {cart.restaurant_name && <p><strong>{cart.restaurant_name}</strong></p>}
        {cart.items.map((i) => (
          <div key={i.dish_id} className="row">
            <span>{i.name}</span>
            <button onClick={() => setQuantity(i.dish_id, i.quantity - 1)} aria-label="Less">−</button>
            {i.quantity}
            <button onClick={() => setQuantity(i.dish_id, i.quantity + 1)} aria-label="More">+</button>
            <span>₹{i.line_total}</span>
          </div>
        ))}
        {cart.items.length > 0 && <p>Total ₹{cart.total} · about {cart.eta_minutes} min</p>}
        {error && <p className="error">{error}</p>}
      </section>
      <section className="card">
        <h3>Orders</h3>
        {orders.length === 0 && <p className="muted">No orders yet</p>}
        {orders.map((o) => (
          <div key={o.order_id} className="order">
            <strong>{o.restaurant_name}</strong> · ₹{o.total}
            <div className="muted">{o.items.map((i) => `${i.quantity}× ${i.name}`).join(', ')}</div>
            <span className={`status ${o.status}`}>{o.status.replaceAll('_', ' ')}</span>
            {['PLACED', 'ACCEPTED'].includes(o.status) && (
              <button onClick={() => act(`/orders/${o.order_id}/cancel`)}>Cancel</button>
            )}
          </div>
        ))}
      </section>
    </aside>
  )
}
