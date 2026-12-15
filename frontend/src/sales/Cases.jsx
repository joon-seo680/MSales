import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import ActivityPanel from './Activities'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import {
  Badge, Empty, Field, ListHeader, OwnerSelect, RecordHeader, Section, fmtDate, urlQ, useAccountOptions, useMeta, useOwnerFilter,
} from './common'

// 고객 문의(케이스): 접수 → 처리중 → (고객 회신 대기) → 종료(처리 결과) · 처리 과정은 활동으로
const PATH = [['new', '접수'], ['working', '처리중'], ['waiting', '고객 회신 대기'], ['closed', '종료']]
const STATUS_COLOR = { new: 'bg-sky-100 text-sky-800', working: 'bg-amber-100 text-amber-800', waiting: 'bg-violet-100 text-violet-800', closed: 'bg-slate-200 text-slate-600' }
const PRIORITY_COLOR = { high: 'text-red-600 font-semibold', medium: 'text-slate-700', low: 'text-slate-400' }
export const CaseBadge = ({ k }) => <Badge cls={STATUS_COLOR[k.status]}>{k.status_label}</Badge>
const TABS = [['open', '진행 중'], ['new', '접수'], ['working', '처리중'], ['waiting', '회신 대기'], ['closed', '종료'], ['', '전체']]

let cmCache = null
function useCaseMeta() {
  const [m, setM] = useState(cmCache)
  useEffect(() => { if (!cmCache) api('/sales/cases-meta').then((r) => { cmCache = r; setM(r) }).catch(() => {}) }, [])
  return m
}

export function CaseList() {
  const navigate = useNavigate()
  const meta = useMeta()
  const cm = useCaseMeta()
  const { can } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [owner, setOwner] = useOwnerFilter('sales-cases')
  const [status, setStatus] = useState(() => (urlQ() ? '' : 'open'))
  const [priority, setPriority] = useState('')
  const [q, setQ] = useState(urlQ)
  const [rows, setRows] = useState([])
  const creating = sp.get('new') === '1'
  const pg = usePaged(rows, 20, 'sales-cases')
  const load = () => api('/sales/cases', { params: { q, status, owner_id: owner, priority } }).then(setRows)
  useEffect(() => { load() }, [status, owner, priority])
  return (
    <>
      <ListHeader type="case" title="고객 문의">
        {can('sales.write') && <button className="btn-primary" onClick={() => setSp({ new: '1' })}>문의 접수</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <div className="flex flex-wrap gap-1">
            {TABS.map(([k, v]) => (
              <button key={k} type="button" onClick={() => setStatus(k)}
                className={`rounded-full px-3 py-1 text-[12.5px] ${status === k ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{v}</button>
            ))}
          </div>
          <span className="text-[12.5px] text-slate-500">{rows.length}건</span>
          <div className="ml-auto flex gap-2">
            <select className="input w-[110px]" value={priority} onChange={(e) => setPriority(e.target.value)}>
              <option value="">전체 중요도</option>
              {Object.entries(cm?.priority ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
            <input className="input w-[220px]" placeholder="번호·제목·거래처 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>번호</th><th>제목</th><th>거래처</th><th>유형</th><th>중요도</th><th>상태</th><th>기한</th><th>담당</th><th>접수일</th></tr></thead>
            <tbody>
              {pg.rows.map((r) => (
                <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/cases/${r.id}`)}>
                  <td className="whitespace-nowrap font-mono text-xs text-blue-700">{r.case_no}</td>
                  <td className="font-semibold">{r.subject}</td>
                  <td>{r.customer_name}</td>
                  <td>{r.type_label}</td>
                  <td className={PRIORITY_COLOR[r.priority]}>{r.priority_label}</td>
                  <td><CaseBadge k={r} /></td>
                  <td className={`whitespace-nowrap ${r.overdue ? 'font-semibold text-red-600' : ''}`}>{fmtDate(r.due_date)}{r.overdue ? ' 지남' : ''}</td>
                  <td>{r.owner_name}</td>
                  <td className="whitespace-nowrap">{fmtDate(r.created_at)}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={9}><Empty>고객 문의가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
      {creating && <CaseForm meta={meta} initial={{ customer_id: sp.get('customer_id') ?? '' }} onClose={() => setSp({})}
        onSaved={(x) => navigate(`/sales/cases/${x.id}`)} />}
    </>
  )
}

function CaseForm({ meta, k, initial = {}, onClose, onSaved }) {
  const cm = useCaseMeta()
  const accounts = useAccountOptions()
  const [contacts, setContacts] = useState([])
  const [orders, setOrders] = useState([])
  const [products, setProducts] = useState([])
  const s = (v) => (v == null ? '' : String(v))
  const [f, setF] = useState(() => ({
    customer_id: s(k?.customer_id ?? initial.customer_id), contact_id: s(k?.contact_id), subject: k?.subject ?? '', description: k?.description ?? '',
    case_type: k?.case_type ?? 'inquiry', priority: k?.priority ?? 'medium', origin: k?.origin ?? '', material_id: s(k?.material_id),
    order_id: s(k?.order_id), due_date: k?.due_date ?? '', owner_id: s(k?.owner_id),
  }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (key) => (e) => setF({ ...f, [key]: e.target.value })
  useEffect(() => { api('/sales/products', { params: { material_type: '' } }).then(setProducts).catch(() => {}) }, [])
  useEffect(() => {
    if (!f.customer_id) { setContacts([]); setOrders([]); return }
    api('/sales/contacts', { params: { customer_id: f.customer_id } }).then(setContacts).catch(() => {})
    api('/sales/orders', { params: { customer_id: f.customer_id } }).then(setOrders).catch(() => {})
  }, [f.customer_id])
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    const n = (v) => (v ? Number(v) : null)
    try {
      const body = { ...f, customer_id: Number(f.customer_id), contact_id: n(f.contact_id), material_id: n(f.material_id), order_id: n(f.order_id),
        owner_id: f.owner_id ? Number(f.owner_id) : (k ? null : undefined), origin: f.origin || null, due_date: f.due_date || null }
      onSaved(await api(k ? `/sales/cases/${k.id}` : '/sales/cases', { method: k ? 'PUT' : 'POST', body }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const opts = (o) => Object.entries(o ?? {}).map(([key, v]) => <option key={key} value={key}>{v}</option>)
  return (
    <Modal title={k ? `문의 수정 · ${k.case_no}` : '고객 문의 접수'} onClose={onClose} wide>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div><label className="label">거래처 *</label>
          <select className="input" value={f.customer_id} onChange={(e) => setF({ ...f, customer_id: e.target.value, contact_id: '', order_id: '' })} autoFocus={!k}>
            <option value="">선택</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div><label className="label">연락처</label>
          <select className="input" value={f.contact_id} onChange={set('contact_id')} disabled={!f.customer_id}>
            <option value="">-</option>
            {contacts.map((c) => <option key={c.id} value={c.id}>{c.name}{c.title ? ` ${c.title}` : ''}</option>)}
          </select>
        </div>
        <div className="col-span-2"><label className="label">제목 *</label><input className="input" value={f.subject} onChange={set('subject')} placeholder="예: 11월 납품분 외관 불량" /></div>
        <div className="col-span-2"><label className="label">내용</label><textarea className="input" rows={4} value={f.description} onChange={set('description')} /></div>
        <div className="grid grid-cols-3 gap-2 col-span-2">
          <div><label className="label">유형</label><select className="input" value={f.case_type} onChange={set('case_type')}>{opts(cm?.types)}</select></div>
          <div><label className="label">중요도</label><select className="input" value={f.priority} onChange={set('priority')}>{opts(cm?.priority)}</select></div>
          <div><label className="label">접수 경로</label><select className="input" value={f.origin} onChange={set('origin')}><option value="">-</option>{opts(cm?.origin)}</select></div>
        </div>
        <div><label className="label">관련 제품</label>
          <select className="input" value={f.material_id} onChange={set('material_id')}>
            <option value="">-</option>
            {products.map((p) => <option key={p.id} value={p.id}>{p.name}{p.spec ? ` / ${p.spec}` : ''}{p.code ? ` (${p.code})` : ''}</option>)}
          </select>
        </div>
        <div><label className="label">관련 수주</label>
          <select className="input" value={f.order_id} onChange={set('order_id')} disabled={!f.customer_id}>
            <option value="">-</option>
            {orders.map((o) => <option key={o.id} value={o.id}>{o.order_no} ({fmtDate(o.order_date)})</option>)}
          </select>
        </div>
        <div><label className="label">처리 기한</label><input className="input" type="date" value={f.due_date ?? ''} onChange={set('due_date')} /></div>
        <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank={k ? '(없음)' : '(나)'} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !f.customer_id || !f.subject.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

export function CaseDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const meta = useMeta()
  const { can } = useAuth()
  const [k, setK] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // edit | close
  const [busy, setBusy] = useState(false)
  const load = () => api(`/sales/cases/${id}`).then(setK).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error && !k) return <p className="text-sm text-red-600">{error}</p>
  if (!k) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const w = can('sales.write')
  const closed = k.status === 'closed'
  const act = async (path, body) => {
    setBusy(true)
    try {
      setK(await api(`/sales/cases/${id}/${path}`, { method: 'POST', body }))
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const del = async () => { if (await confirmDelete(`문의 '${k.case_no}'`, `/sales/cases/${id}`)) navigate('/sales/cases', { replace: true }) }
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/cases">고객 문의</Link> ›</div>
      <RecordHeader type="case" title={k.subject} sub={<><span className="font-mono">{k.case_no}</span> <CaseBadge k={k} /></>}
        fields={[
          { label: '거래처', value: <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${k.customer_id}`}>{k.customer_name}</Link> },
          { label: '연락처', value: k.contact_name && <Link className="text-blue-700 hover:underline" to={`/sales/contacts/${k.contact_id}`}>{k.contact_name}</Link> },
          { label: '유형', value: k.type_label },
          { label: '중요도', value: <span className={PRIORITY_COLOR[k.priority]}>{k.priority_label}</span> },
          { label: '기한', value: k.due_date && <span className={k.overdue ? 'font-semibold text-red-600' : ''}>{fmtDate(k.due_date)}{k.overdue ? ' 지남' : ''}</span> },
          { label: '담당', value: k.owner_name }]}>
        {w && (closed ? (
          <button className="btn-secondary" disabled={busy} onClick={() => act('reopen')}>다시 열기</button>
        ) : <>
          <button className="btn-secondary" onClick={() => setModal('edit')}>수정</button>
          <button className="btn-primary" onClick={() => setModal('close')}>종료</button>
          <button className="btn-secondary text-red-600" onClick={del}>삭제</button>
        </>)}
      </RecordHeader>
      <div className="card mb-3 px-4 py-3">
        <CasePath status={k.status} disabled={busy || !w || closed} onPick={(s) => (s === 'closed' ? setModal('close') : act('status', { status: s }))} />
      </div>
      {k.resolution && (
        <div className={`mb-3 rounded px-3 py-2 text-[13px] ${closed ? 'bg-green-50 text-green-900' : 'bg-slate-100 text-slate-600'}`}>
          <b>처리 결과{closed ? ` (${fmtDate(k.closed_at)} 종료)` : ' (다시 열기 전)'}:</b> <span className="whitespace-pre-wrap">{k.resolution}</span>
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card">
          <h3 className="mb-3 text-[14px] font-bold">상세</h3>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
            <Field label="내용" wide>{k.description}</Field>
            <Field label="접수 경로">{k.origin_label}</Field>
            <Field label="접수일">{fmtDate(k.created_at)}</Field>
            <Field label="관련 제품">{k.material && <Link className="text-blue-700 hover:underline" to={`/sales/products/${k.material.id}`}>{k.material.name}{k.material.spec ? ` / ${k.material.spec}` : ''}</Link>}</Field>
            <Field label="관련 수주">{k.order_id && <Link className="text-blue-700 hover:underline" to={`/sales/orders/${k.order_id}`}>{k.order_no}</Link>}</Field>
            <Field label="최근 수정">{fmtDate(k.updated_at)}</Field>
          </div>
        </div>
        <div className="space-y-3">
          <ActivityPanel link={{ case_id: k.id }} mail={{ pick: { customer_id: k.customer_id }, to: [k.contact_email], subject: `[${k.case_no}] ${k.subject}` }} />
          <FileSection type="case" id={k.id} />
          <PostPanel type="case" id={k.id} />
        </div>
      </div>
      {modal === 'edit' && <CaseForm meta={meta} k={k} onClose={() => setModal(null)} onSaved={(r) => { setModal(null); setK(r) }} />}
      {modal === 'close' && <CloseModal k={k} onClose={() => setModal(null)} onDone={(r) => { setModal(null); setK(r) }} />}
    </>
  )
}

function CasePath({ status, disabled, onPick }) {
  const idx = PATH.findIndex(([key]) => key === status)
  return (
    <div className="flex w-full overflow-hidden rounded-full border" style={{ borderColor: 'var(--border)' }}>
      {PATH.map(([key, label], i) => {
        const cur = i === idx
        const done = i < idx
        const bg = cur ? (key === 'closed' ? 'var(--ok)' : 'var(--info)') : done ? '#d7e6f3' : '#f1f4f7'
        const fg = cur ? '#fff' : done ? '#2f6fa8' : '#5b6675'
        return (
          <button key={key} type="button" disabled={disabled || cur} onClick={() => onPick(key)}
            className={`flex-1 px-2 py-2 text-[12.5px] font-semibold ${i ? 'border-l border-white' : ''} ${disabled || cur ? '' : 'hover:brightness-95'}`}
            style={{ background: bg, color: fg }} title={key === 'closed' ? '처리 결과를 적고 종료' : `${label}(으)로 바꾸기`}>
            {label}
          </button>
        )
      })}
    </div>
  )
}

function CloseModal({ k, onClose, onDone }) {
  const [text, setText] = useState(k.resolution ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      onDone(await api(`/sales/cases/${k.id}/close`, { method: 'POST', body: { resolution: text } }))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={`문의 종료 · ${k.case_no}`} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <div><label className="label">처리 결과 *</label>
          <textarea className="input" rows={5} value={text} onChange={(e) => setText(e.target.value)} autoFocus placeholder="예: 원인 = 포장 파손. 교체품 20개 발송, 포장 보강 요청" /></div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !text.trim()}>종료</button>
        </div>
      </form>
    </Modal>
  )
}

// 거래처 화면의 '고객 문의' 묶음
export function CaseSection({ params, newLink }) {
  const navigate = useNavigate()
  const { can } = useAuth()
  const [rows, setRows] = useState([])
  useEffect(() => { api('/sales/cases', { params: { ...params, status: '' } }).then(setRows).catch(() => {}) }, [JSON.stringify(params)])
  const open = rows.filter((r) => r.status !== 'closed')
  return (
    <Section type="case" title="고객 문의" count={open.length}
      action={can('sales.write') && <button className="btn-secondary px-2 py-1 text-xs" onClick={() => navigate(newLink)}>문의 접수</button>}>
      {rows.length ? (
        <table className="table">
          <tbody>
            {[...open, ...rows.filter((r) => r.status === 'closed')].slice(0, 8).map((r) => (
              <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/cases/${r.id}`)}>
                <td className="font-mono text-xs text-blue-700">{r.case_no}</td>
                <td className="max-w-[150px] truncate">{r.subject}</td>
                <td><CaseBadge k={r} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <Empty>고객 문의가 없습니다.</Empty>}
    </Section>
  )
}
