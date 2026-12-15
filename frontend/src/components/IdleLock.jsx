import { useEffect, useRef, useState } from 'react'
import { draft } from '../api'
import { nowMs } from '../time'

// 자동 로그아웃: 마지막 사용(마우스·키보드·스크롤) 후 idle_minutes 가 지나면 화면을 잠근다.
// - 1분 전에 경고 → [계속 사용]
// - 잠가도 보던 화면·입력하던 내용은 그대로 → 같은 계정 비밀번호로 다시 로그인하면 이어서
// - 탭 여러 개: 마지막 사용 시각을 localStorage 로 함께 씀 (한 탭이라도 쓰고 있으면 안 잠김)
const ACTIVITY_KEY = 'erp_last_activity'
const WARN_MS = 60_000
const EVENTS = ['mousemove', 'mousedown', 'keydown', 'wheel', 'touchstart', 'scroll']

const readLast = () => {
  try {
    return Number(localStorage.getItem(ACTIVITY_KEY)) || 0
  } catch {
    return 0
  }
}
const writeLast = (t) => {
  try {
    localStorage.setItem(ACTIVITY_KEY, String(t))
  } catch { /* 저장 안 돼도 이 탭 기준으로 동작 */ }
}

export default function IdleLock({ user, locked, onLock, onUnlock, onLogout }) {
  const idleMs = Math.max(5, Number(user.idle_minutes) || 30) * 60_000
  const [left, setLeft] = useState(null) // 경고 중이면 남은 초
  const [dirty, setDirty] = useState(false)
  const localLast = useRef(nowMs())
  const lastWrite = useRef(0)
  const warning = left != null

  const touch = (force) => {
    const now = nowMs()
    localLast.current = now
    if (force || now - lastWrite.current > 5000) {
      lastWrite.current = now
      writeLast(now)
    }
  }

  // 로그인·잠금 해제 직후는 지금부터 다시 셈
  useEffect(() => {
    if (!locked) {
      touch(true)
      setLeft(null)
    }
  }, [locked])

  // 사용 감지 (경고 창이 떠 있을 때는 [계속 사용]을 눌러야만 연장)
  useEffect(() => {
    if (locked || warning) return
    const on = () => touch(false)
    EVENTS.forEach((e) => window.addEventListener(e, on, { passive: true, capture: true }))
    return () => EVENTS.forEach((e) => window.removeEventListener(e, on, { capture: true }))
  }, [locked, warning])

  // 저장 안 한 입력 감지 (잠금 화면 안의 입력은 제외)
  useEffect(() => {
    const on = (e) => {
      if (e.target.closest?.('[data-idle-lock]')) return
      draft.dirty = true
    }
    document.addEventListener('input', on, true)
    return () => document.removeEventListener('input', on, true)
  }, [])

  // 1초마다 남은 시간 확인 (절전·백그라운드 탭에서 돌아와도 시각으로 계산하므로 정확)
  useEffect(() => {
    if (locked) return
    const tick = () => {
      const last = Math.max(readLast(), localLast.current)
      const remain = idleMs - (nowMs() - last)
      if (remain <= 0) {
        setLeft(null)
        onLock()
      } else if (remain <= WARN_MS) {
        setDirty(draft.dirty)
        setLeft(Math.ceil(remain / 1000))
      } else {
        setLeft(null)
      }
    }
    tick()
    const t = setInterval(tick, 1000)
    return () => clearInterval(t)
  }, [locked, idleMs])

  // 잠긴 채로 저장 안 한 입력이 있으면 창 닫기·새로고침 때 한 번 더 묻기
  useEffect(() => {
    if (!locked) return
    const on = (e) => {
      if (draft.dirty) {
        e.preventDefault()
        e.returnValue = ''
      }
    }
    window.addEventListener('beforeunload', on)
    return () => window.removeEventListener('beforeunload', on)
  }, [locked])

  if (locked) return <LockScreen user={user} why={locked} idleMin={Math.round(idleMs / 60_000)} onUnlock={onUnlock} onLogout={onLogout} />
  if (!warning) return null
  return (
    <div data-idle-lock className="fixed inset-0 z-[100] flex items-center justify-center px-5" style={{ background: 'rgba(10,14,20,.45)' }}>
      <div className="card w-full max-w-sm space-y-3 text-center">
        <p className="text-base font-semibold">곧 화면이 잠깁니다</p>
        <p className="font-mono text-3xl font-bold text-amber-600">{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</p>
        <p className="text-sm text-slate-600">{Math.round(idleMs / 60_000)}분 동안 사용이 없었습니다. 계속 쓰려면 아래 버튼을 누르세요.</p>
        {dirty && (
          <p className="rounded bg-amber-50 px-2 py-1.5 text-left text-xs text-amber-800">
            저장하지 않은 입력이 있습니다. 잠겨도 다시 로그인하면 그대로 이어서 할 수 있지만, 창을 닫거나 새로고침하면 사라집니다.
          </p>
        )}
        <button type="button" className="btn-primary w-full" autoFocus onClick={() => { touch(true); setLeft(null) }}>계속 사용</button>
      </div>
    </div>
  )
}

function LockScreen({ user, why, idleMin, onUnlock, onLogout }) {
  const [pw, setPw] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  // 잠긴 동안 Esc 가 뒤의 모달을 닫지 않게
  useEffect(() => {
    const on = (e) => {
      if (e.key === 'Escape') e.stopPropagation()
    }
    window.addEventListener('keydown', on, true)
    return () => window.removeEventListener('keydown', on, true)
  }, [])

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await onUnlock(pw)
    } catch (err) {
      setError(err.message)
      setPw('')
    } finally {
      setBusy(false)
    }
  }

  const reason = why === 'idle' ? `${idleMin}분 동안 사용이 없어 화면을 잠갔습니다.`
    : why === 'other' ? '다른 창에서 잠그거나 로그아웃했습니다.'
      : '로그인 시간이 지났습니다.'
  return (
    <div data-idle-lock className="fixed inset-0 z-[100] flex items-center justify-center px-5" style={{ background: 'var(--bg, #F4F6F8)' }}>
      <form className="card w-full max-w-sm space-y-3" onSubmit={submit}>
        <div className="text-center">
          <div className="text-3xl">🔒</div>
          <p className="mt-1 text-base font-semibold">화면 잠금</p>
          <p className="text-sm text-slate-600">{reason}</p>
        </div>
        <div>
          <label className="label">{user.name} ({user.username}) 비밀번호</label>
          <input className="input" type="password" autoFocus autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} />
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button className="btn-primary w-full" disabled={busy || !pw}>{busy ? '확인 중…' : '다시 로그인'}</button>
        <p className="text-center text-xs text-slate-500">다시 로그인하면 보던 화면과 입력하던 내용이 그대로 남아 있습니다.</p>
        <button type="button" className="w-full text-center text-xs text-slate-500 hover:underline"
          onClick={() => {
            if (draft.dirty && !window.confirm('저장하지 않은 입력이 사라집니다. 다른 사용자로 로그인할까요?')) return
            draft.dirty = false
            onLogout()
            window.location.href = '/login'
          }}>다른 사용자로 로그인</button>
      </form>
    </div>
  )
}
