import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import MailModal from './Mail'
import { Empty, KIND, fmtDate, todayStr, useMeta } from './common'

// 활동 패널 (상세 화면 오른쪽): 위에서 통화·미팅·메일·메모·할 일 기록, 아래에 예정된 할 일과 지난 활동
// link: {customer_id} | {contact_id} | {opportunity_id} | {lead_id} | {case_id} — 새 활동이 붙을 곳이자 목록 조건
// mail: 주면 [메일] 버튼 — {pick: 받는 사람 후보 {customer_id}|{lead_id}, to: [..], subject}
export default function ActivityPanel({ link, onChange, mail }) {
  const { can } = useAuth()
  const meta = useMeta()
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const [mailing, setMailing] = useState(false)
  const load = () => api('/sales/activities', { params: link }).then(setRows).catch((e) => setError(e.message))
  const key = JSON.stringify(link)
  useEffect(() => { load() }, [key])
  const changed = () => { load(); onChange?.() }

  const tasks = rows.filter((a) => a.kind === 'task' && !a.is_done).sort((a, b) => (a.activity_date < b.activity_date ? -1 : 1))
  const past = rows.filter((a) => !(a.kind === 'task' && !a.is_done))

  return (
    <div className="card p-0">
      <div className="flex items-center border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
        <h3 className="text-[14px] font-bold">활동</h3>
        {mail && can('sales.write') && (
          <button type="button" className="btn-secondary ml-auto flex items-center gap-1 !py-1 text-[12.5px]" onClick={() => setMailing(true)}>
            <Icon name="mail" className="h-3.5 w-3.5" />메일 보내기
          </button>
        )}
      </div>
      {mailing && <MailModal link={link} pick={mail.pick} to={mail.to} subject={mail.subject} onClose={() => setMailing(false)}
        onSent={() => { setMailing(false); changed() }} />}
      {can('sales.write') && meta && <Composer link={link} kinds={meta.activity_kinds} onSaved={changed} />}
      {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
      <div className="px-4 pb-3">
        <div className="mb-1 mt-3 text-[12px] font-bold" style={{ color: 'var(--text-muted)' }}>예정된 할 일 ({tasks.length})</div>
        {tasks.length ? tasks.map((a) => <Item key={a.id} a={a} link={link} onChange={changed} />) : <Empty>예정된 할 일이 없습니다.</Empty>}
        <div className="mb-1 mt-4 text-[12px] font-bold" style={{ color: 'var(--text-muted)' }}>지난 활동 ({past.length})</div>
        {past.length ? past.map((a) => <Item key={a.id} a={a} link={link} onChange={changed} />) : <Empty>기록한 활동이 없습니다.</Empty>}
      </div>
    </div>
  )
}

function Composer({ link, kinds, onSaved }) {
  const [kind, setKind] = useState('call')
  const [f, setF] = useState({ subject: '', body: '', activity_date: todayStr() })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api('/sales/activities', { method: 'POST', body: { ...link, kind, ...f } })
      setF({ subject: '', body: '', activity_date: todayStr() })
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={save} className="border-b px-4 py-3" style={{ borderColor: 'var(--border)', background: 'var(--surface-alt)' }}>
      <div className="mb-2 flex flex-wrap gap-1">
        {Object.entries(kinds).map(([k, label]) => (
          <button key={k} type="button" onClick={() => setKind(k)}
            className={`flex items-center gap-1 rounded-md border px-2.5 py-1 text-[12.5px] ${kind === k ? 'font-semibold' : 'text-slate-500'}`}
            style={{ background: kind === k ? 'var(--surface)' : 'transparent', borderColor: kind === k ? 'var(--border-strong)' : 'transparent' }}>
            <Icon name={KIND[k].icon} className="h-3.5 w-3.5" />{label}
          </button>
        ))}
      </div>
      <div className="flex gap-2">
        <input className="input flex-1" placeholder={kind === 'task' ? '할 일 (예: 견적서 보내기)' : '제목 (예: 신제품 소개 통화)'} value={f.subject} onChange={set('subject')} />
        <input className="input w-[165px]" type="date" title={kind === 'task' ? '마감일' : '한 날'} value={f.activity_date} onChange={set('activity_date')} />
      </div>
      <textarea className="input mt-2" rows={2} placeholder="내용 (선택)" value={f.body} onChange={set('body')} />
      {error && <p className="mt-1 text-sm text-red-600">{error}</p>}
      <div className="mt-2 flex justify-end">
        <button className="btn-primary" disabled={busy || !f.subject.trim() || !f.activity_date}>{kind === 'task' ? '할 일 추가' : '기록'}</button>
      </div>
    </form>
  )
}

function Item({ a, link, onChange }) {
  const { can } = useAuth()
  const [open, setOpen] = useState(false)
  const toggle = async () => {
    try {
      await api(`/sales/activities/${a.id}/done`, { method: 'POST', body: { is_done: !a.is_done } })
      onChange()
    } catch (e) {
      alert(e.message)
    }
  }
  const del = async () => { if (await confirmDelete(`활동 '${a.subject}'`, `/sales/activities/${a.id}`)) onChange() }
  const k = KIND[a.kind] ?? KIND.note
  return (
    <div className="flex gap-2.5 border-b py-2.5 last:border-0" style={{ borderColor: 'var(--border)' }}>
      <span className="mt-0.5 flex h-7 w-7 flex-none items-center justify-center rounded-full text-white" style={{ background: k.color }}>
        <Icon name={k.icon} className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-start gap-2">
          {a.kind === 'task' && can('sales.write') && (
            <input type="checkbox" className="mt-1" checked={a.is_done} onChange={toggle} title={a.is_done ? '미완료로' : '완료로'} />
          )}
          <button type="button" onClick={() => setOpen((o) => !o)} className={`min-w-0 flex-1 text-left text-[13.5px] font-semibold ${a.is_done && a.kind === 'task' ? 'text-slate-400 line-through' : ''}`}>
            {a.subject}
          </button>
          <span className={`whitespace-nowrap text-[12px] ${a.overdue ? 'font-semibold text-red-600' : ''}`} style={a.overdue ? undefined : { color: 'var(--text-faint)' }}>
            {fmtDate(a.activity_date)}{a.overdue ? ' 지남' : ''}
          </span>
        </div>
        <div className="mt-0.5 text-[12px]" style={{ color: 'var(--text-muted)' }}>
          {a.kind_label}{a.owner_name ? ` · ${a.owner_name}` : ''}
          {a.contact_name && !link.contact_id && <> · <Link className="text-blue-700 hover:underline" to={`/sales/contacts/${a.contact_id}`}>{a.contact_name}</Link></>}
          {a.opportunity_name && !link.opportunity_id && <> · <Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${a.opportunity_id}`}>{a.opportunity_name}</Link></>}
          {!link.customer_id && a.customer_name && !a.opportunity_name && !a.contact_name && <> · {a.customer_name}</>}
          {a.case_label && !link.case_id && <> · <Link className="text-blue-700 hover:underline" to={`/sales/cases/${a.case_id}`}>VOC {a.case_label}</Link></>}
          {a.lead_name && !link.lead_id && <> · <Link className="text-blue-700 hover:underline" to={`/sales/leads/${a.lead_id}`}>리드 {a.lead_name}</Link></>}
        </div>
        {a.email_to && <div className="mt-0.5 truncate text-[12px]" style={{ color: 'var(--text-muted)' }}>받는 사람 {a.email_to}{a.email_cc ? ` · 참조 ${a.email_cc}` : ''}</div>}
        {a.body && (open
          ? <div className="mt-1 whitespace-pre-wrap text-[12.5px]">{a.body}</div>
          : <div className="mt-1 truncate text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{a.body}</div>)}
        {open && can('sales.write') && (
          <div className="mt-1.5 text-right">
            <button type="button" className="text-[12px] text-red-600 hover:underline" onClick={del}>삭제</button>
          </div>
        )}
      </div>
    </div>
  )
}
