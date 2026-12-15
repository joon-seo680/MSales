import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { BrandMark } from '../components/Layout'

export default function Login() {
  const { user, login } = useAuth()
  const navigate = useNavigate()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/" replace />

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await login(username, password)
      navigate('/')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      className="fixed inset-0 flex items-center justify-center p-6"
      style={{ background: 'radial-gradient(1200px 700px at 15% -10%, var(--accent-soft) 0%, transparent 55%), var(--bg)' }}
    >
      <form onSubmit={submit} className="w-full max-w-[400px] rounded-[14px] border px-8 pb-7 pt-9 shadow-lg" style={{ background: 'var(--surface)', borderColor: 'var(--border)' }}>
        <div className="mb-1 flex items-center gap-2.5">
          <BrandMark size={36} color="var(--info)" mark="S" />
          <h1 className="text-[19px] font-bold">M.SALES</h1>
        </div>
        <p className="mb-[26px] mt-0.5 text-[12.5px]" style={{ color: 'var(--text-muted)' }}>
          영업관리 · 리드–영업기회–견적–수주–입금까지 한곳에서
        </p>

        <div className="mb-4">
          <label className="label">사용자 ID</label>
          <input className="input py-2.5" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus autoComplete="username" />
        </div>
        <div className="mb-4">
          <label className="label">비밀번호</label>
          <input className="input py-2.5" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
        </div>
        {error && (
          <p className="mb-3.5 rounded-md px-3 py-[9px] text-[12.5px]" style={{ background: 'var(--danger-soft)', color: 'var(--danger)' }}>{error}</p>
        )}
        <button className="btn-primary w-full py-[11px]" disabled={busy || !username || !password}>
          {busy ? '로그인 중…' : '로그인'}
        </button>

        <div className="mt-[22px] border-t border-dashed pt-[18px] text-[11.5px] leading-relaxed" style={{ borderColor: 'var(--border)', color: 'var(--text-faint)' }}>
          사내망 전용 시스템입니다. 계정이 없거나 비밀번호를 잊었으면 관리자에게 요청하세요.
        </div>
      </form>
    </div>
  )
}
