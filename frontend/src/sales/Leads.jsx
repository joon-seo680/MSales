import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import ActivityPanel from './Activities'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import ListView, { When } from './ListView'
import { aliasOf } from './listCalc'
import { COLUMNS, RECENT_COLUMNS, haystack } from './leadColumns'
import {
  Badge, Field, OwnerSelect, RecordHeader, Tel, addDays, fmtDate, todayStr, useMeta,
} from './common'

// 리드(잠재고객): 신규 → 접촉중 → 적격 → [전환] 거래처·연락처·영업기회 / 부적격
const PATH = [['new', '신규'], ['working', '접촉중'], ['qualified', '적격'], ['converted', '전환']]
const LEAD_COLOR = { new: 'bg-sky-100 text-sky-800', working: 'bg-amber-100 text-amber-800', qualified: 'bg-green-100 text-green-800',
  unqualified: 'bg-slate-200 text-slate-500', converted: 'bg-violet-100 text-violet-800' }
export const LeadBadge = ({ x }) => <Badge cls={LEAD_COLOR[x.status]}>{x.status_label}</Badge>
// 목록 보기 (Salesforce 의 목록 고르기와 같음). params 는 서버에 보내는 조건.
const VIEWS = [
  { key: 'open', label: '모든 진행 중인 리드', group: '목록 보기', params: { status: 'open' } },
  { key: 'all', label: '모든 리드', group: '목록 보기', params: { status: 'all' } },
  { key: 'recent', label: '최근 조회 항목', group: '목록 보기', params: { status: 'all', view: 'recent' }, columns: RECENT_COLUMNS, sort: null, sortLabel: '최근 조회 순', empty: '아직 열어 본 리드가 없습니다. 리드를 열면 여기에 최근 순으로 쌓입니다.' },
  { key: 'unread', label: '내 읽지 않은 리드', group: '목록 보기', params: { status: 'open', view: 'unread' }, empty: '내가 담당하는 리드 중 읽지 않은 것이 없습니다.' },
  { key: 'new', label: '신규 리드', group: '상태별', params: { status: 'new' } },
  { key: 'working', label: '접촉중 리드', group: '상태별', params: { status: 'working' } },
  { key: 'qualified', label: '적격 리드', group: '상태별', params: { status: 'qualified' } },
  { key: 'converted', label: '전환된 리드', group: '상태별', params: { status: 'converted' } },
  { key: 'unqualified', label: '부적격 리드', group: '상태별', params: { status: 'unqualified' } },
]

function useLeadMeta() {
  const [m, setM] = useState(null)
  useEffect(() => { api('/sales/leads-meta').then(setM).catch(() => {}) }, [])
  return m
}

// 열 순서는 Salesforce 목록과 같다. '최근 조회 항목'만 열이 다르다 (leadColumns.js)
const CELLS = {
  created_at: (r) => <td key="created_at"><When v={r.created_at} /></td>,
  company: (r) => <td key="company" className="max-w-[185px]"><Link className="block truncate text-info hover:underline" title={r.company} to={`/sales/leads/${r.id}`}>{r.company}</Link></td>,
  country: (r) => <td key="country" className="max-w-[125px] truncate" title={r.country ?? undefined}>{r.country}</td>,
  name: (r) => <td key="name" className="max-w-[135px]"><Link className="block truncate text-info hover:underline" title={r.name} to={`/sales/leads/${r.id}`}>{r.name}</Link></td>,
  source: (r) => <td key="source" className="whitespace-nowrap">{r.source}</td>,
  owner: (r) => <td key="owner" className="whitespace-nowrap">{r.owner_name ?? (r.sf_owner_name && <span className="text-slate-500" title="Salesforce 의 원래 소유자입니다. 이 앱에는 담당자가 없습니다.">{r.sf_owner_name}</span>)}</td>,
  title: (r) => <td key="title" className="max-w-[135px] truncate 2xl:max-w-[300px]" title={r.title || undefined}>{r.title}</td>,
  phone: (r) => <td key="phone" className="max-w-[132px] truncate 2xl:max-w-[200px]" title={r.phone || undefined}><Tel n={r.phone} color="text-info" /></td>,
  mobile: (r) => <td key="mobile" className="max-w-[132px] truncate 2xl:max-w-[200px]" title={r.mobile || undefined}><Tel n={r.mobile} color="text-info" /></td>,
  email: (r) => <td key="email" className="max-w-[170px] 2xl:max-w-[300px]">{r.email && <a className="block truncate text-info hover:underline" title={r.email} href={`mailto:${r.email}`}>{r.email}</a>}</td>,
  owner_alias: (r) => <td key="owner_alias" className="whitespace-nowrap"><span className={r.owner_name ? '' : 'text-slate-500'} title={r.owner_name ?? (r.sf_owner_name ? `${r.sf_owner_name} · Salesforce 의 원래 소유자입니다. 이 앱에는 담당자가 없습니다.` : undefined)}>{aliasOf(r.owner_name ?? r.sf_owner_name)}</span></td>,
  status: (r) => <td key="status"><LeadBadge x={r} /></td>,
  updated_at: (r) => <td key="updated_at"><When v={r.updated_at ?? r.created_at} /></td>,
  is_unread: (r) => <td key="is_unread" className="text-center">{r.is_unread ? '✓' : ''}</td>,
}
const DEFAULT_SORT = { key: 'created_at', dir: 'desc' }
export function LeadList() {
  const navigate = useNavigate()
  const meta = useMeta()
  const { can } = useAuth()
  const [creating, setCreating] = useState(false)
  return (
    <>
      <ListView name="sales-leads" type="lead" url="/sales/leads" views={VIEWS} columns={COLUMNS} cells={CELLS} haystack={haystack} defaultSort={DEFAULT_SORT}
        searchHint="작성 일자·회사·국가·이름·리드 소스·소유자·상태·수정 일자와 이메일·전화" empty="리드가 없습니다. 명함·문의·전시회 방문자를 리드로 등록하세요.">
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 리드</button>}
      </ListView>
      {creating && <LeadForm meta={meta} onClose={() => setCreating(false)} onSaved={(x) => navigate(`/sales/leads/${x.id}`)} />}
    </>
  )
}

function LeadForm({ meta, lead, onClose, onSaved }) {
  const lm = useLeadMeta()
  const [f, setF] = useState(() => ({
    name: lead?.name ?? '', company: lead?.company ?? '', title: lead?.title ?? '', phone: lead?.phone ?? '', mobile: lead?.mobile ?? '',
    email: lead?.email ?? '', source: lead?.source ?? '', industry: lead?.industry ?? '', rating: lead?.rating ?? '',
    is_foreign: lead?.is_foreign ?? false, country: lead?.country ?? '', description: lead?.description ?? '', owner_id: lead?.owner_id ? String(lead.owner_id) : '',
  }))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      const body = { ...f, owner_id: f.owner_id ? Number(f.owner_id) : (lead ? null : undefined), rating: f.rating || null }
      onSaved(await api(lead ? `/sales/leads/${lead.id}` : '/sales/leads', { method: lead ? 'PUT' : 'POST', body }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={lead ? '리드 수정' : '새 리드'} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div><label className="label">이름 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus /></div>
        <div><label className="label">회사 *</label><input className="input" value={f.company} onChange={set('company')} /></div>
        <div><label className="label">직책</label><input className="input" value={f.title} onChange={set('title')} /></div>
        <div><label className="label">이메일</label><input className="input" value={f.email} onChange={set('email')} /></div>
        <div><label className="label">전화</label><input className="input" value={f.phone} onChange={set('phone')} /></div>
        <div><label className="label">휴대폰</label><input className="input" value={f.mobile} onChange={set('mobile')} /></div>
        <div><label className="label">경로</label>
          <input className="input" list="lead-sources" value={f.source} onChange={set('source')} placeholder="전시회·소개·웹 문의 등" />
          <datalist id="lead-sources">{(lm?.sources ?? []).map((s) => <option key={s} value={s} />)}</datalist>
        </div>
        <div><label className="label">업종</label><input className="input" value={f.industry} onChange={set('industry')} /></div>
        <div><label className="label">등급</label>
          <select className="input" value={f.rating} onChange={set('rating')}>
            <option value="">-</option>
            {Object.entries(meta?.ratings ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank={lead ? '(없음)' : '(나)'} /></div>
        <div><label className="label">국가</label><input className="input" value={f.country} onChange={set('country')} maxLength={100} /></div>
        <label className="flex items-center gap-2 self-end pb-2 text-[13px]"><input type="checkbox" checked={f.is_foreign} onChange={(e) => setF({ ...f, is_foreign: e.target.checked })} />해외 업체</label>
        <div className="col-span-2"><label className="label">메모</label><textarea className="input" rows={3} value={f.description} onChange={set('description')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !f.name.trim() || !f.company.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

export function LeadDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const meta = useMeta()
  const { can } = useAuth()
  const [x, setX] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // edit | convert
  const [busy, setBusy] = useState(false)
  const load = () => api(`/sales/leads/${id}`).then(setX).catch((e) => setError(e.message))
  useEffect(() => {
    load()
    api(`/sales/leads/${id}/viewed`, { method: 'POST' }).catch(() => {}) // 최근 조회 항목·읽지 않음. 실패해도 상세는 보여 준다
  }, [id])
  if (error && !x) return <p className="text-sm text-red-600">{error}</p>
  if (!x) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const w = can('sales.write') && x.status !== 'converted'
  const setStatus = async (status) => {
    let reason = null
    if (status === 'unqualified') {
      reason = window.prompt('부적격 사유를 입력하세요. (예: 예산 없음, 경쟁사 고객, 연락 안 됨)')
      if (!reason?.trim()) return
    }
    setBusy(true)
    try {
      setX(await api(`/sales/leads/${id}/status`, { method: 'POST', body: { status, reason } }))
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const del = async () => { if (await confirmDelete(`리드 '${x.company} ${x.name}'`, `/sales/leads/${id}`)) navigate('/sales/leads', { replace: true }) }
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/leads">리드</Link> ›</div>
      <RecordHeader type="lead" title={`${x.name}${x.title ? ` ${x.title}` : ''}`} sub={<><span>{x.company}</span> <LeadBadge x={x} /></>}
        fields={[{ label: '이메일', value: x.email }, { label: '전화', value: x.mobile || x.phone }, { label: '경로', value: x.source },
          { label: '등급', value: meta?.ratings?.[x.rating] }, { label: '담당', value: x.owner_name ?? (x.sf_owner_name ? `없음 (Salesforce: ${x.sf_owner_name})` : null) }]}>
        {w && <>
          <button className="btn-secondary" onClick={() => setModal('edit')}>수정</button>
          {x.status !== 'unqualified' && <button className="btn-primary" onClick={() => setModal('convert')}>전환</button>}
          {x.status !== 'unqualified'
            ? <button className="btn-secondary" disabled={busy} onClick={() => setStatus('unqualified')}>부적격</button>
            : <button className="btn-secondary" disabled={busy} onClick={() => setStatus('working')}>다시 접촉중으로</button>}
          <button className="btn-secondary text-red-600" onClick={del}>삭제</button>
        </>}
      </RecordHeader>
      {x.status !== 'unqualified' && (
        <div className="card mb-3 px-4 py-3">
          <LeadPath status={x.status} disabled={busy || !w} onPick={(s) => (s === 'converted' ? setModal('convert') : setStatus(s))} />
        </div>
      )}
      {x.status === 'unqualified' && <p className="mb-3 rounded bg-slate-100 px-3 py-2 text-[13px] text-slate-600">부적격 사유: {x.unqualified_reason}</p>}
      {x.status === 'converted' && (
        <p className="mb-3 rounded bg-violet-50 px-3 py-2 text-[13px] text-violet-800">
          {fmtDate(x.converted_at)} 전환 → 계정 <Link className="font-semibold underline" to={`/sales/accounts/${x.converted_customer_id}`}>{x.converted_customer_name}</Link>
          {' · '}<Link className="underline" to={`/sales/contacts/${x.converted_contact_id}`}>연락처</Link>
          {x.converted_opportunity_id && <> · 기회 <Link className="underline" to={`/sales/opportunities/${x.converted_opportunity_id}`}>{x.converted_opportunity_name}</Link></>}
        </p>
      )}
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card">
          <h3 className="mb-3 text-[14px] font-bold">상세</h3>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
            <Field label="이름">{x.name}</Field>
            <Field label="회사">{x.company}{x.is_foreign ? ' (해외)' : ''}</Field>
            <Field label="국가">{x.country}</Field>
            <Field label="직책">{x.title}</Field>
            <Field label="업종">{x.industry}</Field>
            <Field label="이메일">{x.email}</Field>
            <Field label="전화">{x.phone}</Field>
            <Field label="휴대폰">{x.mobile}</Field>
            <Field label="경로">{x.source}</Field>
            <Field label="메모" wide>{x.description}</Field>
            <Field label="등록일">{fmtDate(x.created_at)}</Field>
            <Field label="최근 수정">{fmtDate(x.updated_at)}</Field>
          </div>
        </div>
        <div className="space-y-3">
          <ActivityPanel link={{ lead_id: x.id }} mail={{ pick: { lead_id: x.id }, to: [x.email] }} />
          <FileSection type="lead" id={x.id} />
          <PostPanel type="lead" id={x.id} />
        </div>
      </div>
      {modal === 'edit' && <LeadForm meta={meta} lead={x} onClose={() => setModal(null)} onSaved={(r) => { setModal(null); setX(r) }} />}
      {modal === 'convert' && <ConvertModal x={x} meta={meta} onClose={() => setModal(null)} onDone={(r) => { setModal(null); setX(r) }} />}
    </>
  )
}

// 진행 표시줄: 지난 단계는 파랑, 지금 단계는 진하게. 누르면 그 상태로 (전환은 전환 창)
function LeadPath({ status, disabled, onPick }) {
  const idx = PATH.findIndex(([k]) => k === status)
  return (
    <div className="flex w-full overflow-hidden rounded-full border" style={{ borderColor: 'var(--border)' }}>
      {PATH.map(([k, label], i) => {
        const cur = i === idx
        const done = i < idx
        const bg = cur ? (k === 'converted' ? 'var(--ok)' : 'var(--info)') : done ? '#d7e6f3' : '#f1f4f7'
        const fg = cur ? '#fff' : done ? '#2f6fa8' : '#5b6675'
        return (
          <button key={k} type="button" disabled={disabled || cur} onClick={() => onPick(k)}
            className={`flex-1 px-2 py-2 text-[12.5px] font-semibold ${i ? 'border-l border-white' : ''} ${disabled || cur ? '' : 'hover:brightness-95'}`}
            style={{ background: bg, color: fg }} title={k === 'converted' ? '계정·연락처·기회로 전환' : `${label}(으)로 바꾸기`}>
            {label}
          </button>
        )
      })}
    </div>
  )
}

function ConvertModal({ x, meta, onClose, onDone }) {
  const [matches, setMatches] = useState(null)
  const [cid, setCid] = useState('') // '' = 새 거래처
  const [mkOpp, setMkOpp] = useState(true)
  const [o, setO] = useState({ name: `${x.company} 첫 거래`, amount: '', currency: x.is_foreign ? 'USD' : 'KRW', close_date: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    api(`/sales/leads/${x.id}/matches`).then((m) => { setMatches(m); if (m.customers.length === 1) setCid(String(m.customers[0].id)) }).catch(() => setMatches({ customers: [], contacts: [] }))
    setO((v) => ({ ...v, close_date: addDays(90) }))
  }, [x.id])
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onDone(await api(`/sales/leads/${x.id}/convert`, { method: 'POST', body: {
        customer_id: cid ? Number(cid) : null,
        opportunity_name: mkOpp ? o.name : null, amount: Number(o.amount) || 0, currency: o.currency, close_date: o.close_date || todayStr(),
      } }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`리드 전환 · ${x.company} ${x.name}`} onClose={busy ? () => {} : onClose}>
      <form onSubmit={save} className="space-y-3">
        <div>
          <label className="label">계정</label>
          <label className="flex items-center gap-2 text-[13px]"><input type="radio" checked={cid === ''} onChange={() => setCid('')} />새 계정 만들기: <b>{x.company}</b>{x.is_foreign ? ' (해외)' : ''}</label>
          {matches?.customers.map((c) => (
            <label key={c.id} className="mt-1 flex items-center gap-2 text-[13px]">
              <input type="radio" checked={cid === String(c.id)} onChange={() => setCid(String(c.id))} />기존 계정에 붙이기: <b>{c.name}</b>{c.is_foreign ? ' (해외)' : ''}{!c.is_active && ' (사용중지)'}
            </label>
          ))}
          {matches && !matches.customers.length && <p className="mt-1 text-[12px] text-slate-500">비슷한 이름의 계정이 없습니다.</p>}
          {matches?.contacts.length > 0 && (
            <p className="mt-2 rounded bg-amber-50 px-2 py-1.5 text-[12px] text-amber-800">
              같은 이메일의 연락처가 이미 있습니다: {matches.contacts.map((c) => `${c.customer_name} ${c.name}`).join(', ')}
            </p>
          )}
        </div>
        <div className="rounded border p-3" style={{ borderColor: 'var(--border)' }}>
          <label className="flex items-center gap-2 text-[13px] font-semibold"><input type="checkbox" checked={mkOpp} onChange={(e) => setMkOpp(e.target.checked)} />기회도 만들기 (단계: 발굴)</label>
          {mkOpp && (
            <div className="mt-2 grid grid-cols-2 gap-2">
              <div className="col-span-2"><label className="label">기회명</label><input className="input" value={o.name} onChange={(e) => setO({ ...o, name: e.target.value })} /></div>
              <div className="flex gap-2">
                <div className="flex-1"><label className="label">예상 금액</label><input className="input text-right" type="number" min="0" step="any" value={o.amount} onChange={(e) => setO({ ...o, amount: e.target.value })} /></div>
                <div className="w-20"><label className="label">통화</label>
                  <select className="input" value={o.currency} onChange={(e) => setO({ ...o, currency: e.target.value })}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select></div>
              </div>
              <div><label className="label">마감 예정일</label><input className="input" type="date" value={o.close_date} onChange={(e) => setO({ ...o, close_date: e.target.value })} /></div>
            </div>
          )}
        </div>
        <p className="text-[12px] text-slate-500">
          연락처 '{x.name}'을 만들고, 리드에 기록한 활동은 계정·연락처로 옮깁니다. 전환한 리드는 더 고칠 수 없습니다.
          {!cid && ' 새 계정은 M.MFG 고객에도 같이 생깁니다 (사업자번호·주소는 나중에 고객 화면에서).'}
        </p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>취소</button>
          <button className="btn-primary" disabled={busy || (mkOpp && !o.name.trim())}>{busy ? '전환 중…' : '전환'}</button>
        </div>
      </form>
    </Modal>
  )
}
