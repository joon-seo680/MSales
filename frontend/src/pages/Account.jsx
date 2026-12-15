import { useState } from 'react'
import { api } from '../api'

export default function Account() {
  return (
    <div className="flex flex-wrap items-start gap-4">
      <PasswordCard />
    </div>
  )
}

function PasswordCard() {
  const [form, setForm] = useState({ current_password: '', new_password: '', confirm: '' })
  const [msg, setMsg] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    if (form.new_password !== form.confirm) return setMsg({ error: true, text: '새 비밀번호가 서로 다릅니다.' })
    try {
      await api('/auth/password', {
        method: 'POST',
        body: { current_password: form.current_password, new_password: form.new_password },
      })
      setForm({ current_password: '', new_password: '', confirm: '' })
      setMsg({ text: '비밀번호를 변경했습니다.' })
    } catch (err) {
      setMsg({ error: true, text: err.message })
    }
  }

  const field = (key, label) => (
    <div>
      <label className="label">{label}</label>
      <input className="input" type="password" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </div>
  )

  return (
    <form onSubmit={submit} className="card w-full max-w-sm space-y-3">
      <h1 className="text-lg font-bold">비밀번호 변경</h1>
      {field('current_password', '현재 비밀번호')}
      {field('new_password', '새 비밀번호 (8자 이상)')}
      {field('confirm', '새 비밀번호 확인')}
      {msg && <p className={`text-sm ${msg.error ? 'text-red-600' : 'text-green-700'}`}>{msg.text}</p>}
      <button className="btn-primary">변경</button>
    </form>
  )
}
