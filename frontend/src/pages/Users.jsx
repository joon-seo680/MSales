import { useEffect, useState } from 'react'
import { api, confirmDelete, fmtDateTime, POSITIONS, ROLES } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { diffDays, kstDate, todayStr } from '../time'

export default function Users() {
  const { user: me } = useAuth()
  const [rows, setRows] = useState([])
  const pg = usePaged(rows)
  const [editing, setEditing] = useState(null)

  const load = () => api('/users').then(setRows)
  useEffect(() => {
    load()
  }, [])

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1>사용자·권한</h1>
        <button className="btn-primary" onClick={() => setEditing({})}>+ 사용자 등록</button>
      </div>
      <div className="card p-0">
        <table className="table">
          <thead>
            <tr><th>아이디</th><th>이름</th><th>부서</th><th>이메일</th><th>역할</th><th>직급</th><th>상태</th><th>마지막 로그인</th><th></th></tr>
          </thead>
          <tbody>
            {pg.rows.map((u) => (
              <tr key={u.id} className={u.is_active ? '' : 'text-slate-400'}>
                <td className="font-mono">{u.username}</td>
                <td>{u.name}</td>
                <td>{u.department}</td>
                <td>{u.email}</td>
                <td>{ROLES[u.role]}</td>
                <td>{u.position === 'executive' ? <span className="rounded bg-violet-100 px-1.5 py-0.5 text-xs text-violet-800">임원</span> : POSITIONS.staff}</td>
                <td>{u.is_active ? '사용' : '사용중지'}</td>
                <td className={`whitespace-nowrap text-[13px] ${u.is_active && staleLogin(u) ? 'font-semibold text-amber-700' : ''}`}
                  title={u.is_active && staleLogin(u) ? '90일 넘게 로그인 안 함 — 퇴사·휴직이면 사용중지' : undefined}>
                  {u.last_login_at ? fmtDateTime(u.last_login_at) : <span className="text-slate-400">기록 없음</span>}
                </td>
                <td className="whitespace-nowrap text-right">
                  <button className="btn-secondary mr-1" onClick={() => setEditing(u)}>수정</button>
                  {u.id !== me.id && <button className="btn-danger" onClick={async () => (await confirmDelete(`${u.name}(${u.username})`, `/users/${u.id}`, '작업 이력이 있는 계정은 삭제되지 않으며 사용중지로 처리해야 합니다.')) && load()}>삭제</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager pg={pg} />
      </div>
      <SessionSettings />
      <div className="card text-sm text-slate-600">
        <p className="mb-1 font-semibold">역할별 권한</p>
        <ul className="list-disc pl-5">
          <li>관리자: 전체 기능 + 할인 승인·목표 입력·담당자 일괄 변경·결제조건·사용자 관리</li>
          <li>영업: 리드·거래처·연락처·영업기회·견적·수주·고객 문의 등록/수정. 담당자로 지정할 수 있는 역할은 영업뿐입니다.</li>
          <li>회계(경영지원): 수주 진행 현황 조회, 선적 완료·입금 확인</li>
          <li>개발/생산: 수주 진행 현황 조회, 생산지시 등록·완료</li>
          <li>구매/자재: 수주 진행 현황 조회</li>
        </ul>
      </div>
      {editing && (
        <UserForm user={editing} isSelf={editing.id === me.id} onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            load()
          }} />
      )}
    </div>
  )
}

const staleLogin = (u) => u.last_login_at && diffDays(todayStr(), kstDate(u.last_login_at)) > 90

// 자동 로그아웃(화면 잠금) 시간
function SessionSettings() {
  const [v, setV] = useState(null)
  const [min, setMin] = useState('')
  const [msg, setMsg] = useState('')
  useEffect(() => {
    api('/users/session-settings').then((r) => { setV(r); setMin(String(r.idle_minutes)) }).catch((e) => setMsg(e.message))
  }, [])
  const save = async () => {
    setMsg('')
    try {
      const r = await api('/users/session-settings', { method: 'PUT', body: { idle_minutes: Number(min) } })
      setV(r); setMin(String(r.idle_minutes))
      setMsg('저장했습니다. 각자 다음에 로그인하거나 화면을 새로 열 때부터 적용됩니다.')
    } catch (e) {
      setMsg(e.message)
    }
  }
  if (!v) return msg ? <p className="text-sm text-red-600">{msg}</p> : null
  return (
    <div className="card space-y-2 text-sm">
      <p className="font-semibold">자동 로그아웃</p>
      <div className="flex flex-wrap items-center gap-2">
        <span>사용이 없으면</span>
        <input type="number" min="5" max="480" className="input w-20 text-right" value={min} onChange={(e) => setMin(e.target.value)} />
        <span>분 뒤 화면 잠금 (1분 전 경고)</span>
        <button type="button" className="btn-secondary" disabled={!(Number(min) >= 5 && Number(min) <= 480) || Number(min) === v.idle_minutes} onClick={save}>저장</button>
      </div>
      <p className="text-xs text-slate-500">5~480분. 잠겨도 보던 화면은 그대로 남고, 비밀번호를 다시 넣으면 이어서 쓸 수 있습니다. 계속 사용 중이어도 로그인 후 {v.max_hours}시간이 지나면 한 번 다시 로그인합니다.</p>
      {msg && <p className="text-xs text-slate-600">{msg}</p>}
    </div>
  )
}

function UserForm({ user, isSelf, onClose, onSaved }) {
  const isNew = !user.id
  const [form, setForm] = useState({
    username: user.username ?? '',
    name: user.name ?? '',
    department: user.department ?? '',
    email: user.email ?? '',
    role: user.role ?? 'sales',
    position: user.position ?? 'staff',
    is_active: user.is_active ?? true,
    password: '',
  })
  const [error, setError] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  const submit = async (e) => {
    e.preventDefault()
    try {
      if (isNew) {
        await api('/users', { method: 'POST', body: form })
      } else {
        const { name, department, email, role, position, is_active, password } = form
        await api(`/users/${user.id}`, {
          method: 'PATCH',
          body: { name, department, email, role, position, is_active, password: password || null },
        })
      }
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <Modal title={isNew ? '사용자 등록' : `사용자 수정 - ${user.username}`} onClose={onClose}>
      <form onSubmit={submit} className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="label">아이디 *</label>
            <input className="input" value={form.username} onChange={set('username')} disabled={!isNew} required />
          </div>
          <div>
            <label className="label">이름 *</label>
            <input className="input" value={form.name} onChange={set('name')} required />
          </div>
          <div>
            <label className="label">부서</label>
            <input className="input" value={form.department} onChange={set('department')} />
          </div>
          <div>
            <label className="label">역할 *</label>
            <select className="input" value={form.role} onChange={set('role')} disabled={isSelf}>
              {Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div>
            <label className="label">직급 *</label>
            <select className="input" value={form.position} onChange={set('position')}>
              {Object.entries(POSITIONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </div>
          <div className="col-span-2">
            <label className="label">이메일</label>
            <input className="input" type="email" value={form.email} onChange={set('email')} placeholder="name@example.com" />
            <p className="mt-1 text-xs text-slate-500">견적서·메일을 보낼 때 참조로 들어가고, 거래처가 회신하면 이 주소로 옵니다.</p>
          </div>
          <div className="col-span-2">
            <label className="label">{isNew ? '초기 비밀번호 * (8자 이상)' : '비밀번호 재설정 (비우면 유지)'}</label>
            <input className="input" type="password" value={form.password} onChange={set('password')} required={isNew} />
          </div>
          {!isNew && !isSelf && (
            <label className="flex items-center gap-1 text-sm">
              <input type="checkbox" checked={form.is_active} onChange={set('is_active')} /> 사용
            </label>
          )}
        </div>
        {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary">저장</button>
        </div>
      </form>
    </Modal>
  )
}
