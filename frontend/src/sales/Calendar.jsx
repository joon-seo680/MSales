import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import { WEEKDAYS, diffDays, fmtTime, fromKstInput, kstDate, monthEnd, shiftDays, shiftMonth, sundayOf, toKstInput, todayStr, weekday } from '../time'
import { actLink } from './ActivityList'
import { ListHeader, OwnerSelect, useAccountOptions, useMeta, useOwnerFilter } from './common'

const MAX = 4 // 하루 칸에 보이는 줄 수 (넘으면 '+n건')

// 달력: 일정(파랑)과 할 일(초록 · 지난 것 빨강)을 한국 날짜로 보여 준다
export function CalendarPage() {
  const { can, user } = useAuth()
  const meta = useMeta()
  const [sp, setSp] = useSearchParams()
  const ym = /^\d{4}-\d{2}$/.test(sp.get('m') ?? '') ? sp.get('m') : todayStr().slice(0, 7)
  const setYm = (v) => setSp({ m: v })
  const [owner, setOwner] = useOwnerFilter('calendar')
  const [r, setR] = useState({ events: [], tasks: [] })
  const [modal, setModal] = useState(null) // {event} | {day} 새 일정 | {list: 날짜}
  const [error, setError] = useState('')
  const first = sundayOf(`${ym}-01`)
  const weeks = Math.ceil((diffDays(monthEnd(ym), first) + 1) / 7)
  const days = Array.from({ length: weeks * 7 }, (_, i) => shiftDays(first, i))
  const last = days[days.length - 1]
  const load = () => api('/sales/calendar', { params: { date_from: first, date_to: last, owner_id: owner } }).then((x) => { setR(x); setError('') }).catch((e) => setError(e.message))
  useEffect(() => { load() }, [ym, owner])
  const today = todayStr()
  const of = (d) => [
    ...r.events.filter((e) => e.start_date <= d && d <= e.end_date).map((e) => ({ k: `e${e.id}`, event: e, text: e.title, time: !e.all_day && e.start_date === d ? fmtTime(e.start_at) : '' })),
    ...r.tasks.filter((t) => t.date === d).map((t) => ({ k: `t${t.id}`, task: t, text: t.subject })),
  ]
  const w = can('sales.write')
  return (
    <>
      <ListHeader type="event" title={`${ym.slice(0, 4)}년 ${Number(ym.slice(5))}월`}>
        <button className="btn-secondary" aria-label="이전 달" onClick={() => setYm(shiftMonth(ym, -1))}>‹</button>
        <button className="btn-secondary" onClick={() => setYm(today.slice(0, 7))}>오늘</button>
        <button className="btn-secondary" aria-label="다음 달" onClick={() => setYm(shiftMonth(ym, 1))}>›</button>
        <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[150px]" />
        {w && <button className="btn-primary" onClick={() => setModal({ day: ym === today.slice(0, 7) ? today : `${ym}-01` })}>새 일정</button>}
      </ListHeader>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}
      <div className="card p-0 overflow-x-auto">
        <div className="min-w-[720px]">
          <div className="grid grid-cols-7 border-b text-center text-[12px] font-bold" style={{ borderColor: 'var(--border)', background: 'var(--surface-alt)', color: 'var(--text-muted)' }}>
            {WEEKDAYS.map((x, i) => <div key={x} className={`py-2 ${i === 0 ? 'text-red-600' : ''}`}>{x}</div>)}
          </div>
          <div className="grid grid-cols-7">
            {days.map((d) => {
              const items = of(d)
              const out = !d.startsWith(ym)
              return (
                <div key={d} className={`min-h-[112px] border-b border-r p-1 ${w ? 'cursor-pointer' : ''}`} style={{ borderColor: 'var(--border)', background: out ? '#f6f8fa' : undefined }}
                  onClick={() => w && setModal({ day: d })}>
                  <div className="mb-0.5 flex justify-end">
                    <span className={`flex h-6 min-w-6 items-center justify-center rounded-full px-1 text-[12px] ${d === today ? 'font-bold text-white' : out ? 'text-slate-400' : weekday(d) === 0 ? 'text-red-600' : ''}`} style={d === today ? { background: 'var(--info)' } : undefined}>{Number(d.slice(8))}</span>
                  </div>
                  <div className="space-y-0.5">{items.slice(0, MAX).map((x) => <Chip key={x.k} x={x} onOpen={(e) => setModal({ event: e })} />)}</div>
                  {items.length > MAX && <button type="button" className="mt-0.5 px-1 text-[11.5px] font-semibold text-blue-700 hover:underline" onClick={(e) => { e.stopPropagation(); setModal({ list: d }) }}>+{items.length - MAX}건 더</button>}
                </div>
              )
            })}
          </div>
        </div>
      </div>
      <div className="mt-2 flex flex-wrap gap-4 px-1 text-[12px]" style={{ color: 'var(--text-muted)' }}>
        <span><i className="mr-1 inline-block h-2.5 w-2.5 rounded-sm" style={{ background: 'var(--info)' }} />일정</span>
        <span>☐ 할 일 (☑ 끝남, 빨강 = 기한 지남). 할 일은 각 자료의 '활동' 칸에서 등록합니다.</span>
      </div>
      {modal?.list && (
        <Modal title={`${modal.list} (${WEEKDAYS[weekday(modal.list)]})`} onClose={() => setModal(null)}>
          <div className="space-y-1">{of(modal.list).map((x) => <Chip key={x.k} x={x} onOpen={(e) => setModal({ event: e })} />)}</div>
        </Modal>
      )}
      {(modal?.day || modal?.event) && <EventForm key={modal.event?.id ?? modal.day} event={modal.event} day={modal.day} meta={meta} me={user} canWrite={w}
        onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
    </>
  )
}

function Chip({ x, onOpen }) {
  if (x.task) {
    const t = x.task
    const to = actLink(t)
    const cls = `block truncate rounded px-1 text-[11.5px] leading-[18px] hover:underline ${t.is_done ? 'text-slate-400 line-through' : t.overdue ? 'font-semibold text-red-600' : 'text-green-800'}`
    const title = `${t.subject}${t.customer_name ? ` · ${t.customer_name}` : ''}${t.owner_name ? ` · ${t.owner_name}` : ''}`
    return to ? <Link to={to} className={cls} title={title} onClick={(e) => e.stopPropagation()}>{t.is_done ? '☑' : '☐'} {t.subject}</Link> : <span className={cls} title={title}>{t.subject}</span>
  }
  const e = x.event
  return (
    <button type="button" className="block w-full truncate rounded px-1 text-left text-[11.5px] leading-[18px]" title={`${e.title}${e.customer_name ? ` · ${e.customer_name}` : ''}${e.owner_name ? ` · ${e.owner_name}` : ''}`}
      style={e.all_day || e.start_date !== e.end_date ? { background: 'var(--info)', color: '#fff' } : { background: 'var(--info-soft)', color: '#1f4f7a' }}
      onClick={(ev) => { ev.stopPropagation(); onOpen(e) }}>{x.time && <b className="mr-1">{x.time}</b>}{e.title}</button>
  )
}

// customerId: 새 일정에 미리 고를 계정
export function EventForm({ event: ev, day, customerId, meta, me, canWrite, onClose, onSaved }) {
  const accounts = useAccountOptions()
  const [opps, setOpps] = useState([])
  const [f, setF] = useState(() => ({
    title: ev?.title ?? '', description: ev?.description ?? '', location: ev?.location ?? '', all_day: ev?.all_day ?? false,
    start_date: ev?.start_date ?? day, end_date: ev?.end_date ?? day,
    start_at: ev && !ev.all_day ? toKstInput(ev.start_at) : `${ev?.start_date ?? day}T10:00`, end_at: ev && !ev.all_day ? toKstInput(ev.end_at) : `${ev?.start_date ?? day}T11:00`,
    customer_id: String(ev?.customer_id ?? customerId ?? ''), opportunity_id: ev?.opportunity_id ? String(ev.opportunity_id) : '',
    owner_id: ev ? (ev.owner_id ? String(ev.owner_id) : '') : me.role === 'sales' ? String(me.id) : '',
  }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!f.customer_id) { setOpps([]); return }
    api('/sales/opportunities', { params: { customer_id: f.customer_id } }).then(setOpps).catch(() => {})
  }, [f.customer_id])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  // 시작을 옮기면 끝도 같은 길이로 따라간다 (같은 날 안에서는 한 시간)
  const setStart = (e) => {
    const v = e.target.value
    setF({ ...f, start_at: v, end_at: v && f.end_at <= v ? nextHour(v) : f.end_at })
  }
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    const n = (v) => (v ? Number(v) : null)
    try {
      await api(ev ? `/sales/events/${ev.id}` : '/sales/events', { method: ev ? 'PUT' : 'POST', body: {
        title: f.title, description: f.description || null, location: f.location || null, all_day: f.all_day,
        ...(f.all_day ? { start_date: f.start_date, end_date: f.end_date || f.start_date } : { start_at: fromKstInput(f.start_at), end_at: fromKstInput(f.end_at) }),
        customer_id: n(f.customer_id), opportunity_id: n(f.opportunity_id), owner_id: n(f.owner_id) } })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={ev ? (canWrite ? '일정 수정' : '일정') : '새 일정'} onClose={onClose}>
      <form onSubmit={save}>
        <fieldset disabled={!canWrite} className="grid grid-cols-2 gap-3">
          <div className="col-span-2"><label className="label">제목 *</label><input className="input" value={f.title} onChange={set('title')} autoFocus placeholder="예: A사 방문 상담" /></div>
          <label className="col-span-2 flex items-center gap-2 text-[13px]"><input type="checkbox" checked={f.all_day} onChange={(e) => setF({ ...f, all_day: e.target.checked })} />종일</label>
          {f.all_day ? <>
            <div><label className="label">시작일 *</label><input className="input" type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value, end_date: f.end_date < e.target.value ? e.target.value : f.end_date })} /></div>
            <div><label className="label">끝나는 날</label><input className="input" type="date" min={f.start_date} value={f.end_date} onChange={set('end_date')} /></div>
          </> : <>
            <div><label className="label">시작 *</label><input className="input" type="datetime-local" value={f.start_at} onChange={setStart} /></div>
            <div><label className="label">끝 *</label><input className="input" type="datetime-local" min={f.start_at} value={f.end_at} onChange={set('end_at')} /></div>
          </>}
          <div className="col-span-2"><label className="label">장소</label><input className="input" value={f.location} onChange={set('location')} /></div>
          <div><label className="label">계정</label><select className="input" value={f.customer_id} onChange={(e) => setF({ ...f, customer_id: e.target.value, opportunity_id: '' })}><option value="">-</option>{accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></div>
          <div><label className="label">기회</label><select className="input" value={f.opportunity_id} disabled={!f.customer_id} onChange={set('opportunity_id')}><option value="">-</option>{opps.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></div>
          <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank="(없음)" /></div>
          <div className="col-span-2"><label className="label">내용</label><textarea className="input" rows={3} value={f.description} onChange={set('description')} /></div>
        </fieldset>
        {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
        <div className="mt-3 flex gap-2">
          {ev && canWrite && <button type="button" className="btn-secondary text-red-600" onClick={async () => { if (await confirmDelete(`일정 '${ev.title}'`, `/sales/events/${ev.id}`)) onSaved() }}>삭제</button>}
          {ev?.customer_id && <Link className="btn-secondary" to={`/sales/accounts/${ev.customer_id}`}>계정 보기</Link>}
          <button type="button" className="btn-secondary ml-auto" onClick={onClose}>{canWrite ? '취소' : '닫기'}</button>
          {canWrite && <button className="btn-primary" disabled={busy || !f.title.trim()}>저장</button>}
        </div>
      </form>
    </Modal>
  )
}

// '2026-12-15T23:30' → 한 시간 뒤 (자정을 넘으면 다음 날)
const nextHour = (v) => {
  const h = Number(v.slice(11, 13)) + 1
  return h < 24 ? `${v.slice(0, 11)}${String(h).padStart(2, '0')}${v.slice(13, 16)}` : `${shiftDays(kstDate(v.slice(0, 10)), 1)}T00${v.slice(13, 16)}`
}
