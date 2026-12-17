import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import { fmtTime, shiftDays, thisMonth } from '../time'
import { EventForm } from './Calendar'
import MailModal from './Mail'
import RowMenu from './RowMenu'
import { Empty, KIND, OwnerOptions, fmtDate, todayStr, useMeta } from './common'

// Salesforce 모양의 활동 기록: 위에 기록 단추, 아래에 '예정 및 기한 초과'와 달마다 묶은 지난 활동 (일정도 함께)
const PAGE = 30
const EVENT = { icon: 'calendar', color: '#b45fd1' }
const NAME = { call: '통화', meeting: '미팅', email: '이메일', note: '메모', task: '업무', event: '이벤트' }
const PERIODS = [['', '모든 시간'], ['7', '지난 7일'], ['30', '지난 30일'], ['90', '지난 90일'], ['365', '지난 1년'], ['next7', '다음 7일']]
const ALL = { period: '', mine: false, kinds: [] }

const did = (x) => {
  if (x.kind === 'event') return '이벤트'
  if (x.kind === 'task') return x.is_done ? '업무를 완료함' : '업무가 예정됨'
  return x.kind === 'email' ? '이메일이 기록됨' : `${NAME[x.kind]}${x.kind === 'note' ? '가' : '이'} 기록됨`
}

// 2026-11 → 지난 달 / 2개월 전 / 1년 전
const ago = (ym) => {
  const n = (y) => Number(y.slice(0, 4)) * 12 + Number(y.slice(5, 7))
  const d = n(thisMonth()) - n(ym)
  if (d === 0) return '이번 달'
  if (d < 0) return d === -1 ? '다음 달' : `${-d}개월 후`
  if (d === 1) return '지난 달'
  return d < 12 ? `${d}개월 전` : `${Math.floor(d / 12)}년 전`
}

// 단추 + ▾ 묶음
function Split({ icon, color, label, onClick, items }) {
  return (
    <span className="flex">
      <button type="button" title={label} aria-label={label} onClick={onClick} className="flex items-center rounded-l-md border bg-white px-2.5 py-1 hover:bg-slate-100" style={{ borderColor: 'var(--border-strong)' }}>
        <span className="flex h-6 w-6 items-center justify-center rounded text-white" style={{ background: color }}><Icon name={icon} className="h-3.5 w-3.5" /></span>
      </button>
      <RowMenu label={`${label} 더 보기`} items={items} className="!h-auto !rounded-l-none border-l-0" />
    </span>
  )
}

export default function Timeline({ customerId, contacts = [], opportunities = [], onChange }) {
  const { can, user } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const w = can('sales.write')
  const [acts, setActs] = useState(null)
  const [events, setEvents] = useState([])
  const [error, setError] = useState('')
  const [f, setF] = useState(ALL)
  const [filtering, setFiltering] = useState(false)
  const [open, setOpen] = useState(() => new Set()) // 펼친 활동
  const [shut, setShut] = useState(() => new Set()) // 접은 묶음
  const [limit, setLimit] = useState(PAGE)
  const [modal, setModal] = useState(null) // { act, kind } | { event } | { mail }

  const load = () => Promise.all([
    api('/sales/activities', { params: { customer_id: customerId, limit: 1000 } }).then(setActs),
    api('/sales/events', { params: { customer_id: customerId } }).then(setEvents),
  ]).then(() => setError('')).catch((e) => { setActs((x) => x ?? []); setError(e.message) })
  useEffect(() => { setActs(null); setEvents([]); setLimit(PAGE); setOpen(new Set()); load() }, [customerId])
  const changed = () => { setModal(null); load(); onChange?.() }

  const { coming, past } = useMemo(() => {
    const today = todayStr()
    const all = [
      ...(acts ?? []).map((a) => ({ ...a, key: `a${a.id}`, date: a.activity_date, who: a.owner_name ?? a.sf_owner_name, wait: a.kind === 'task' && !a.is_done })),
      ...events.map((e) => ({ ...e, key: `e${e.id}`, kind: 'event', subject: e.title, body: e.description, date: e.start_date, who: e.owner_name, wait: e.end_date >= today })),
    ].filter((x) => {
      if (f.mine && x.owner_id !== user.id) return false
      if (f.kinds.length && !f.kinds.includes(x.kind)) return false
      if (f.period === 'next7') return x.date >= today && x.date <= shiftDays(today, 7)
      return !f.period || (x.date >= shiftDays(today, -Number(f.period)) && x.date <= today)
    })
    return {
      coming: all.filter((x) => x.wait).sort((a, b) => a.date.localeCompare(b.date)),
      past: all.filter((x) => !x.wait).sort((a, b) => b.date.localeCompare(a.date)),
    }
  }, [acts, events, f, user.id])

  const shown = past.slice(0, limit)
  const months = [...new Set(shown.map((x) => x.date.slice(0, 7)))]
  const keys = [...coming, ...shown].map((x) => x.key)
  const opened = keys.length > 0 && keys.every((k) => open.has(k))
  const flip = (set, setSet) => (k) => { const n = new Set(set); if (!n.delete(k)) n.add(k); setSet(n) }
  const flipGroup = flip(shut, setShut)
  const flipItem = flip(open, setOpen)
  const log = (kind) => setModal({ kind })
  const done = async (x) => {
    try {
      await api(`/sales/activities/${x.id}/done`, { method: 'POST', body: { is_done: !x.is_done } })
      changed()
    } catch (e) {
      alert(e.message)
    }
  }
  const del = async (x) => { if (await confirmDelete(`${NAME[x.kind]} '${x.subject}'`, x.kind === 'event' ? `/sales/events/${x.id}` : `/sales/activities/${x.id}`)) changed() }
  const item = (x, i, list) => (
    <Item key={x.key} x={x} last={i === list.length - 1} open={open.has(x.key)} onToggle={() => flipItem(x.key)}
      menu={w && [
        ['편집', () => setModal(x.kind === 'event' ? { event: x } : { act: x, kind: x.kind })],
        x.kind === 'task' && [x.is_done ? '미완료로 바꾸기' : '완료로 표시', () => done(x)],
        ['삭제', () => del(x), { danger: true }],
      ]} />
  )
  const link = 'text-info hover:underline'

  return (
    <div className="px-3 py-3">
      {w && (
        <div className="mb-3 flex flex-wrap gap-2">
          <Split icon="phone" color={KIND.call.color} label="통화 기록" onClick={() => log('call')} items={[['통화 기록', () => log('call')], ['미팅 기록', () => log('meeting')], ['메모 기록', () => log('note')]]} />
          <Split icon="check" color={KIND.task.color} label="새 업무" onClick={() => log('task')} items={[['새 업무', () => log('task')], ['업무 목록 보기', () => navigate('/sales/activities')]]} />
          <Split icon="calendar" color={EVENT.color} label="새 이벤트" onClick={() => setModal({ event: null })} items={[['새 이벤트', () => setModal({ event: null })], ['캘린더 보기', () => navigate('/sales/calendar')]]} />
          <Split icon="mail" color={KIND.email.color} label="이메일 보내기" onClick={() => setModal({ mail: true })} items={[['이메일 보내기', () => setModal({ mail: true })], ['보낸 이메일 기록', () => log('email')]]} />
        </div>
      )}

      <div className="mb-2 text-right text-[12px] text-slate-500">
        <div className="flex items-center justify-end gap-2">
          <span>필터: {PERIODS.find(([k]) => k === f.period)[1]} • {f.mine ? '내 활동' : '모든 활동'} • {f.kinds.length ? f.kinds.map((k) => NAME[k]).join(', ') : '모든 유형'}</span>
          <button type="button" className="flex h-7 w-7 items-center justify-center rounded border bg-white hover:bg-slate-100" style={{ borderColor: 'var(--border-strong)' }} title="필터" aria-label="필터" aria-expanded={filtering} onClick={() => setFiltering(!filtering)}><Icon name="cog" className="h-4 w-4" /></button>
        </div>
        <div className="mt-1">
          <button type="button" className={link} onClick={load}>새로 고침</button> • <button type="button" className={link} disabled={!keys.length} onClick={() => { setOpen(opened ? new Set() : new Set(keys)); setShut(new Set()) }}>{opened ? '모두 축소' : '모두 확장'}</button> • <button type="button" className={link} onClick={() => { setF(ALL); setLimit(Infinity); setShut(new Set()) }}>모두 보기</button>
        </div>
      </div>
      {filtering && (
        <div className="mb-3 space-y-2 rounded-md border bg-slate-50 p-3 text-[13px]" style={{ borderColor: 'var(--border)' }}>
          <div className="grid grid-cols-2 gap-2">
            <label><span className="label">기간</span><select className="input" value={f.period} onChange={(e) => setF({ ...f, period: e.target.value })}>{PERIODS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label><span className="label">활동</span><select className="input" value={f.mine ? '1' : ''} onChange={(e) => setF({ ...f, mine: !!e.target.value })}><option value="">모든 활동</option><option value="1">내 활동</option></select></label>
          </div>
          <fieldset className="flex flex-wrap gap-x-3 gap-y-1"><legend className="label">유형 (고르지 않으면 모두)</legend>
            {Object.entries(NAME).map(([k, v]) => <label key={k} className="flex items-center gap-1"><input type="checkbox" checked={f.kinds.includes(k)} onChange={() => setF({ ...f, kinds: f.kinds.includes(k) ? f.kinds.filter((y) => y !== k) : [...f.kinds, k] })} />{v}</label>)}
          </fieldset>
          <div className="text-right"><button type="button" className={link} onClick={() => setF(ALL)}>필터 지우기</button></div>
        </div>
      )}
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}

      {!acts ? <p className="py-4 text-center text-[13px] text-slate-500">불러오는 중…</p> : <>
        <Group title="예정 및 기한 초과" shut={shut.has('coming')} onToggle={() => flipGroup('coming')}>
          {coming.length ? coming.map(item) : <Empty>표시할 활동이 없습니다.{w && <><br />이메일을 보내거나, 업무를 예약하는 등의 방법으로 시작할 수 있습니다.</>}</Empty>}
        </Group>
        {months.map((m) => (
          <Group key={m} title={`${Number(m.slice(5))}월 • ${m.slice(0, 4)}`} right={ago(m)} shut={shut.has(m)} onToggle={() => flipGroup(m)}>
            {shown.filter((x) => x.date.startsWith(m)).map(item)}
          </Group>
        ))}
        {!past.length && <p className="py-3 text-center text-[12.5px] text-slate-500">지난 활동이 없습니다.</p>}
        {past.length > limit && <div className="pt-2 text-center"><button type="button" className="btn-secondary" onClick={() => setLimit(limit + PAGE)}>이전 활동 더 보기 ({(past.length - limit).toLocaleString()}건 남음)</button></div>}
      </>}

      {modal?.kind && <ActivityForm act={modal.act} kind={modal.kind} customerId={customerId} contacts={contacts} opportunities={opportunities} meta={meta} onClose={() => setModal(null)} onSaved={changed} />}
      {modal && 'event' in modal && <EventForm event={modal.event} day={todayStr()} customerId={customerId} meta={meta} me={user} canWrite={w} onClose={() => setModal(null)} onSaved={changed} />}
      {modal?.mail && <MailModal link={{ customer_id: customerId }} pick={{ customer_id: customerId }} onClose={() => setModal(null)} onSent={changed} />}
    </div>
  )
}

const Chevron = ({ open }) => <Icon name="arrow" className={`h-3.5 w-3.5 flex-none transition ${open ? 'rotate-90' : ''}`} />

function Group({ title, right, shut, onToggle, children }) {
  return (
    <section className="mb-2">
      <button type="button" aria-expanded={!shut} onClick={onToggle} className="flex w-full items-center gap-1.5 rounded bg-slate-100 px-2 py-1.5 text-left text-[12.5px] font-bold hover:bg-slate-200">
        <Chevron open={!shut} />{title}{right && <span className="ml-auto font-semibold">{right}</span>}
      </button>
      {!shut && <div className="pt-2">{children}</div>}
    </section>
  )
}

function Item({ x, last, open, onToggle, menu }) {
  const k = x.kind === 'event' ? EVENT : KIND[x.kind] ?? KIND.note
  const time = x.kind === 'event' && !x.all_day ? `${fmtTime(x.start_at)} ~ ${fmtTime(x.end_at)}` : ''
  return (
    <div className="flex gap-2 pl-1">
      <button type="button" className="mt-1.5 self-start text-slate-500 hover:text-slate-800" aria-label={open ? '접기' : '펼치기'} aria-expanded={open} onClick={onToggle}><Chevron open={open} /></button>
      <div className="flex flex-none flex-col items-center">
        <span className="flex h-6 w-6 items-center justify-center rounded text-white" style={{ background: k.color }} title={NAME[x.kind]}><Icon name={k.icon} className="h-3.5 w-3.5" /></span>
        {!last && <span className="w-0.5 flex-1" style={{ background: k.color, opacity: 0.6 }} />}
      </div>
      <div className="min-w-0 flex-1 pb-4">
        <div className="flex items-start gap-2">
          <button type="button" onClick={onToggle} className={`min-w-0 flex-1 break-words text-left text-[13.5px] text-info hover:underline ${x.kind === 'task' && x.is_done ? 'line-through' : ''}`}>{x.subject}</button>
          <span className={`whitespace-nowrap pt-0.5 text-[12px] ${x.overdue ? 'font-semibold text-red-600' : 'text-slate-500'}`}>{Number(x.date.slice(5, 7))}. {Number(x.date.slice(8, 10))}.{x.overdue && ' 기한 초과'}</span>
          {menu && <RowMenu items={menu} label={`${x.subject} 메뉴`} />}
        </div>
        <div className="text-[12.5px] text-slate-600">{x.who && <><b className="font-semibold">{x.who}</b> · </>}{did(x)}{time && ` · ${time}`}</div>
        {open && (
          <div className="mt-1.5 space-y-1 rounded-md bg-slate-50 px-3 py-2 text-[12.5px]">
            <div className="text-slate-500">{fmtDate(x.date)}{x.kind === 'event' && x.end_date !== x.date && ` ~ ${fmtDate(x.end_date)}`}{x.location && ` · 장소 ${x.location}`}</div>
            {x.contact_id && <div>연락처 <Link className="text-info hover:underline" to={`/sales/contacts/${x.contact_id}`}>{x.contact_name}</Link></div>}
            {x.opportunity_id && <div>기회 <Link className="text-info hover:underline" to={`/sales/opportunities/${x.opportunity_id}`}>{x.opportunity_name}</Link></div>}
            {x.case_id && <div>VOC <Link className="text-info hover:underline" to={`/sales/cases/${x.case_id}`}>{x.case_label}</Link></div>}
            {x.email_to && <div className="break-words">받는 사람 {x.email_to}{x.email_cc && ` · 참조 ${x.email_cc}`}</div>}
            <div className="whitespace-pre-wrap break-words">{x.body || <span className="text-slate-500">적어 둔 내용이 없습니다.</span>}</div>
          </div>
        )}
      </div>
    </div>
  )
}

// 활동 새로 만들기·편집
function ActivityForm({ act, kind, customerId, contacts, opportunities, meta, onClose, onSaved }) {
  const { user } = useAuth()
  const [f, setF] = useState(() => ({
    kind, subject: act?.subject ?? '', body: act?.body ?? '', activity_date: act?.activity_date ?? todayStr(),
    contact_id: String(act?.contact_id ?? ''), opportunity_id: String(act?.opportunity_id ?? ''),
    owner_id: String(act ? act.owner_id ?? '' : user.role === 'sales' ? user.id : ''),
  }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const n = (v) => (v ? Number(v) : null)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const keep = act ? { case_id: act.case_id, lead_id: act.lead_id, is_done: f.kind === 'task' ? act.is_done : true } : {}
      await api(act ? `/sales/activities/${act.id}` : '/sales/activities', { method: act ? 'PUT' : 'POST', body: {
        ...keep, customer_id: customerId, kind: f.kind, subject: f.subject, body: f.body || null, activity_date: f.activity_date,
        contact_id: n(f.contact_id), opportunity_id: n(f.opportunity_id), owner_id: n(f.owner_id) } })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  const title = act ? `${NAME[f.kind]} 편집` : { task: '새 업무', email: '보낸 이메일 기록' }[kind] ?? `${NAME[kind]} 기록`
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label" htmlFor="act-subject">제목 *</label><input id="act-subject" className="input" maxLength={200} value={f.subject} onChange={set('subject')} autoFocus /></div>
        <div><label className="label" htmlFor="act-date">{f.kind === 'task' ? '기한 *' : '날짜 *'}</label><input id="act-date" className="input" type="date" value={f.activity_date} onChange={set('activity_date')} /></div>
        <div><label className="label" htmlFor="act-owner">담당</label><select id="act-owner" className="input" value={f.owner_id} onChange={set('owner_id')}><option value="">(없음)</option><OwnerOptions meta={meta} value={f.owner_id} /></select></div>
        <div><label className="label" htmlFor="act-contact">연락처</label><select id="act-contact" className="input" value={f.contact_id} onChange={set('contact_id')}><option value="">(없음)</option>{contacts.map((c) => <option key={c.id} value={c.id}>{c.name}{c.title ? ` (${c.title})` : ''}</option>)}</select></div>
        <div><label className="label" htmlFor="act-opp">기회</label><select id="act-opp" className="input" value={f.opportunity_id} onChange={set('opportunity_id')}><option value="">(없음)</option>{opportunities.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></div>
        <div className="col-span-2"><label className="label" htmlFor="act-body">내용</label><textarea id="act-body" className="input" rows={6} value={f.body} onChange={set('body')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy || !f.subject.trim() || !f.activity_date}>저장</button></div>
      </form>
    </Modal>
  )
}
