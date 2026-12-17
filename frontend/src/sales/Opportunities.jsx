import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete, fmtQty } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import ActivityPanel from './Activities'
import { matLabel } from './Products'
import { LineEditor, QuoteSection, lineAmount } from './Quotes'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { fmtDateSf, fmtDateTimeSf, shiftMonth, thisMonth } from '../time'
import ListView from './ListView'
import { COLUMNS, haystack, ownerOf } from './oppColumns'
import {
  Empty, Field, OwnerSelect, OwnerOptions, Pills, RecordHeader, StageBadge, StagePath, Tabs, addDays, askLostReason, fmtDate, money, moneys, moneySf,
  useAccountOptions, useMeta, useOwnerFilter,
} from './common'

// 단계 바꾸기 (실주면 사유를 물음). 바뀐 영업기회를 돌려주고, 취소하면 null
async function moveStage(o, stage, reason) {
  let lost_reason = null
  if (stage === 'lost') {
    lost_reason = reason || askLostReason()
    if (!lost_reason) return null
  }
  return api(`/sales/opportunities/${o.id}/stage`, { method: 'POST', body: { stage, lost_reason } })
}

const G1 = '목록 보기'
const ASC = { key: 'close_date', dir: 'asc' }
const DESC = { key: 'close_date', dir: 'desc' }
const inMonth = (n) => (rows) => rows.filter((o) => fmtDate(o.close_date).startsWith(shiftMonth(thisMonth(), n)))
const late = (o) => !o.is_closed && fmtDate(o.close_date) < addDays(0)
const VIEWS = [
  { key: 'pipeline', label: '기회 파이프라인', group: G1, params: { status: 'open' }, sort: ASC, filter: '마감되지 않음', empty: '진행 중인 기회가 없습니다.' },
  { key: 'won', label: '수주', group: G1, params: { status: 'won' }, sort: DESC, filter: '단계 = 수주' },
  { key: 'mine', label: '내 기회', group: G1, params: { status: 'open' }, sort: ASC, filter: '소유자 = 나, 마감되지 않음', prep: (rows, me) => rows.filter((o) => o.owner_id === me.id), empty: '내가 담당하는 진행 중 기회가 없습니다.' },
  { key: 'this-month', label: '이번 달 마감', group: G1, sort: ASC, filter: '예상 마감일 = 이번 달', prep: inMonth(0), empty: '이번 달에 마감하는 기회가 없습니다.' },
  { key: 'next-month', label: '다음 달 마감', group: G1, sort: ASC, filter: '예상 마감일 = 다음 달', prep: inMonth(1), empty: '다음 달에 마감하는 기회가 없습니다.' },
  { key: 'overdue', label: '마감일 초과', group: G1, params: { status: 'open' }, sort: ASC, filter: '예상 마감일 < 오늘, 마감되지 않음', prep: (rows) => rows.filter(late), empty: '마감일이 지난 기회가 없습니다.' },
  { key: 'all', label: '모든 기회', group: G1, sort: DESC },
  { key: 'recent', label: '최근 조회 항목', group: G1, params: { view: 'recent' }, sort: null, sortLabel: '최근 조회 순', empty: '아직 열어 본 기회가 없습니다. 기회를 열면 여기에 최근 순으로 쌓입니다.' },
  { key: 'kanban', label: '칸반 보드', group: '다른 보기', render: () => <KanbanView /> },
]
const OppLink = ({ o }) => <Link className="block truncate text-info hover:underline" title={o.name} to={`/sales/opportunities/${o.id}`}>{o.name}</Link>
const Owner = ({ o }) => <span className={o.owner_name ? '' : 'text-slate-500'} title={!o.owner_name && o.sf_owner_name ? 'Salesforce 의 원래 소유자입니다. 이 앱에는 담당자가 없습니다.' : undefined}>{ownerOf(o)}</span>
const CELLS = {
  name: (o) => <td key="name" className="max-w-[340px]"><OppLink o={o} /></td>,
  customer: (o) => <td key="customer" className="max-w-[260px] 2xl:max-w-[300px]"><Link className="block truncate text-info hover:underline" title={o.customer_name} to={`/sales/accounts/${o.customer_id}`}>{o.customer_name}</Link></td>,
  stage: (o) => <td key="stage"><StageBadge o={o} /></td>,
  amount: (o) => <td key="amount" className="whitespace-nowrap">{moneySf(o.amount, o.currency)}</td>,
  probability: (o) => <td key="probability">{o.probability}%</td>,
  close_date: (o) => <td key="close_date" className={`whitespace-nowrap ${late(o) ? 'text-red-600' : ''}`} title={late(o) ? '예상 마감일이 지났습니다' : undefined}>{fmtDateSf(o.close_date)}</td>,
  owner: (o) => <td key="owner" className="whitespace-nowrap"><Owner o={o} /></td>,
}

// 보기·열·정렬은 예전 앱(3001)의 기회 목록과 같다 (oppColumns.js)
export function OppList() {
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  return (
    <>
      <ListView name="sales-opps" type="opportunity" url="/sales/opportunities" views={VIEWS} columns={COLUMNS} cells={CELLS} haystack={haystack} defaultSort={ASC}
        searchHint="모든 열과 연락처·경로·다음 할 일" empty="기회가 없습니다.">
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 기회</button>}
      </ListView>
      {creating && <OppForm meta={meta} onClose={() => setCreating(false)} onSaved={(o) => navigate(`/sales/opportunities/${o.id}`)} />}
    </>
  )
}

// 칸반 보드: 진행 중 + 최근 90일 안에 종료된 건
function KanbanView() {
  const { can } = useAuth()
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('opps')
  const [due, setDue] = useState('')
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const load = () => api('/sales/opportunities', { params: { owner_id: owner } })
    .then((r) => setRows(r.filter((o) => !o.is_closed || fmtDate(o.close_date) >= addDays(-90)))).catch((e) => setError(e.message))
  useEffect(() => { load() }, [owner])
  const shown = due === 'late' ? rows.filter(late) : due ? inMonth(due === 'this' ? 0 : 1)(rows) : rows
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
        <span className="text-[12.5px] text-slate-500">{shown.length.toLocaleString()}건 · 끌어 놓으면 단계가 바뀝니다</span>
        <Pills tabs={[['', '모든 마감일'], ['this', '이번 달'], ['next', '다음 달'], ['late', '마감일 초과']]} value={due} onChange={setDue} />
        <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input ml-auto w-[176px]" />
      </div>
      {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
      <div className="p-3">{meta && <Kanban rows={shown} stages={meta.stages} onMoved={load} canEdit={can('sales.write')} />}</div>
    </>
  )
}

// 칸반 보드: 카드를 다른 단계 열로 끌어 놓으면 단계가 바뀐다
function Kanban({ rows, stages, onMoved, canEdit }) {
  const navigate = useNavigate()
  const [drag, setDrag] = useState(null)
  const [over, setOver] = useState(null)
  const drop = async (stage) => {
    const o = rows.find((r) => r.id === drag)
    setDrag(null)
    setOver(null)
    if (!o || o.stage === stage) return
    try {
      if (await moveStage(o, stage)) onMoved()
    } catch (e) {
      alert(e.message)
    }
  }
  const today = addDays(0)
  return (
    <div className="flex gap-2.5 overflow-x-auto pb-2">
      {stages.map((s) => {
        const cards = rows.filter((o) => o.stage === s.key)
        const sums = {}
        cards.forEach((o) => { sums[o.currency] = (sums[o.currency] ?? 0) + o.amount })
        return (
          <div key={s.key}
            className="flex w-[250px] flex-none flex-col rounded-[10px] border"
            style={{ background: over === s.key ? 'var(--info-soft)' : 'var(--surface-alt)', borderColor: over === s.key ? 'var(--info)' : 'var(--border)' }}
            onDragOver={(e) => { if (canEdit && drag) { e.preventDefault(); setOver(s.key) } }}
            onDragLeave={() => setOver((v) => (v === s.key ? null : v))}
            onDrop={(e) => { e.preventDefault(); drop(s.key) }}>
            <div className="border-b px-3 py-2" style={{ borderColor: 'var(--border)' }}>
              <div className="flex items-center gap-1.5 text-[13px] font-bold">
                <span className={`h-2 w-2 rounded-full ${s.key === 'won' ? 'bg-green-600' : s.key === 'lost' ? 'bg-red-500' : 'bg-blue-500'}`} />
                {s.label}<span className="font-medium" style={{ color: 'var(--text-faint)' }}>({cards.length})</span>
              </div>
              <div className="mt-0.5 truncate text-[12px]" style={{ color: 'var(--text-muted)' }}>{moneys(sums)}</div>
            </div>
            <div className="flex min-h-[120px] flex-col gap-2 p-2">
              {cards.map((o) => (
                <div key={o.id} draggable={canEdit}
                  onDragStart={() => setDrag(o.id)} onDragEnd={() => { setDrag(null); setOver(null) }}
                  onClick={() => navigate(`/sales/opportunities/${o.id}`)}
                  className={`cursor-pointer rounded-lg border px-3 py-2.5 shadow-sm transition hover:shadow ${drag === o.id ? 'opacity-50' : ''}`}
                  style={{ background: 'var(--surface)', borderColor: 'var(--border)' }}>
                  <div className="text-[13px] font-semibold text-blue-700">{o.name}</div>
                  <div className="mt-0.5 truncate text-[12px]" style={{ color: 'var(--text-muted)' }}>{o.customer_name}</div>
                  <div className="mt-1.5 flex items-center justify-between text-[12px]">
                    <b>{money(o.amount, o.currency)}</b>
                    <span className={!o.is_closed && fmtDate(o.close_date) < today ? 'font-semibold text-red-600' : ''} style={!o.is_closed && fmtDate(o.close_date) < today ? undefined : { color: 'var(--text-faint)' }}>
                      {fmtDate(o.close_date)}
                    </span>
                  </div>
                  {o.owner_name && <div className="mt-1 text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{o.owner_name}</div>}
                </div>
              ))}
            </div>
          </div>
        )
      })}
    </div>
  )
}

const EMPTY = {
  name: '', customer_id: '', contact_id: '', stage: 'prospecting', amount: '', currency: 'KRW', probability: '',
  close_date: '', source: '', next_step: '', description: '', lost_reason: '', owner_id: '',
}

// 영업기회 등록·수정. opp 를 주면 수정, initial 로 거래처·연락처를 미리 고를 수 있음
export function OppForm({ meta, opp, initial, onClose, onSaved }) {
  const { user } = useAuth()
  const accounts = useAccountOptions()
  const [f, setF] = useState(() => {
    const base = opp ?? { ...EMPTY, close_date: addDays(30), owner_id: user.role === 'sales' ? user.id : '', ...initial }
    return Object.fromEntries(Object.keys(EMPTY).map((k) => [k, base[k] ?? EMPTY[k]]))
  })
  const [contacts, setContacts] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!f.customer_id) { setContacts([]); return }
    api('/sales/contacts', { params: { customer_id: f.customer_id } }).then(setContacts).catch(() => {})
  }, [f.customer_id])
  const set = (k) => (e) => {
    const v = e.target.value
    const n = { ...f, [k]: v }
    if (k === 'customer_id') n.contact_id = ''
    if (k === 'stage') n.probability = '' // 단계를 바꾸면 기본 확률 (직접 적으면 그 값)
    setF(n)
  }
  const stage = meta?.stages?.find((s) => s.key === f.stage)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = {
        ...f, customer_id: Number(f.customer_id), contact_id: f.contact_id ? Number(f.contact_id) : null,
        owner_id: f.owner_id ? Number(f.owner_id) : null, amount: f.amount === '' ? 0 : Number(f.amount),
        probability: f.probability === '' ? null : Number(f.probability),
      }
      const r = opp
        ? await api(`/sales/opportunities/${opp.id}`, { method: 'PUT', body })
        : await api('/sales/opportunities', { method: 'POST', body })
      onSaved(r)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={opp ? `기회 수정 — ${opp.name}` : '새 기회'} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label">기회 이름 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus placeholder="예: 2027년 A 모듈 연간 공급" /></div>
        <div><label className="label">업체명 *</label>
          <select className="input" value={f.customer_id} onChange={set('customer_id')}>
            <option value="">업체 선택</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div><label className="label">연락처</label>
          <select className="input" value={f.contact_id ?? ''} onChange={set('contact_id')} disabled={!f.customer_id}>
            <option value="">(없음)</option>
            {contacts.map((x) => <option key={x.id} value={x.id}>{x.name}{x.title ? ` (${x.title})` : ''}</option>)}
          </select>
        </div>
        <div><label className="label">단계 *</label>
          <select className="input" value={f.stage} onChange={set('stage')}>
            {(meta?.stages ?? []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
        </div>
        <div><label className="label">성공 확률 (%)</label>
          <input className="input" type="number" min="0" max="100" value={f.probability} onChange={set('probability')}
            placeholder={stage ? `단계 기본 ${stage.probability}` : ''} disabled={stage?.closed} />
        </div>
        <div><label className="label">금액</label>
          {opp?.lines?.length ? <div className="input bg-slate-50 text-slate-600">{money(opp.amount, f.currency)} <span className="text-[11.5px]">(제품 품목 합계)</span></div>
            : <input className="input" type="number" min="0" step="any" value={f.amount} onChange={set('amount')} />}</div>
        <div><label className="label">통화</label>
          <select className="input" value={f.currency} onChange={set('currency')}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div><label className="label">{stage?.closed ? '종료일 *' : '예상 마감일 *'}</label><input className="input" type="date" value={fmtDate(f.close_date)} onChange={set('close_date')} /></div>
        <div><label className="label">기회 소유자</label>
          <select className="input" value={f.owner_id ?? ''} onChange={set('owner_id')}>
            <option value="">(없음)</option>
            <OwnerOptions meta={meta} value={f.owner_id} />
          </select>
        </div>
        {f.stage === 'lost' && <div className="col-span-2"><label className="label">실주 사유 *</label><input className="input" value={f.lost_reason ?? ''} onChange={set('lost_reason')} /></div>}
        <div><label className="label">경로</label><input className="input" value={f.source ?? ''} onChange={set('source')} placeholder="예: 소개, 전시회, 홈페이지" /></div>
        <div><label className="label">다음 할 일</label><input className="input" value={f.next_step ?? ''} onChange={set('next_step')} placeholder="예: 샘플 평가 결과 확인" /></div>
        <div className="col-span-2"><label className="label">설명</label><textarea className="input" rows={3} value={f.description ?? ''} onChange={set('description')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !f.name.trim() || !f.customer_id || !f.close_date}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

export function OppDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [o, setO] = useState(null)
  const [tab, setTab] = useState('detail')
  const [acts, setActs] = useState(null) // 활동 건수
  const [hist, setHist] = useState([])
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const loadActs = () => api('/sales/activities', { params: { opportunity_id: id } }).then((r) => setActs(r.length)).catch(() => {})
  const load = () => Promise.all([
    api(`/sales/opportunities/${id}`).then(setO).catch((e) => setError(e.message)),
    api(`/sales/opportunities/${id}/history`).then(setHist).catch(() => {}),
  ])
  useEffect(() => {
    load()
    loadActs()
    api(`/sales/opportunities/${id}/viewed`, { method: 'POST' }).catch(() => {}) // 최근 조회 항목. 실패해도 상세는 보여 준다
  }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!o || !meta) return <div className="p-4 text-slate-500">불러오는 중…</div>

  const w = can('sales.write')
  const at = meta.stages.findIndex((s) => s.key === o.stage)
  const next = o.is_closed ? null : meta.stages[at + 1] // 협상 다음은 수주. 실주는 막대나 [단계 변경]에서
  const pick = async (stage, reason) => {
    if (stage === o.stage) return
    const label = meta.stages.find((s) => s.key === stage)?.label
    if (stage !== 'lost' && !window.confirm(`단계를 '${label}'(으)로 바꿀까요?`)) return
    setBusy(true)
    try {
      if (await moveStage(o, stage, reason)) await load()
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const del = async () => { if (await confirmDelete(`기회 '${o.name}'`, `/sales/opportunities/${o.id}`)) navigate('/sales/opportunities') }
  const account = <Link className="text-info hover:underline" to={`/sales/accounts/${o.customer_id}`}>{o.customer_name}</Link>

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-info hover:underline" to="/sales/opportunities">기회</Link> ›</div>
      <RecordHeader type="opportunity" title={o.name}
        fields={[
          { label: '업체명', value: account },
          { label: '금액', value: moneySf(o.amount, o.currency) },
          { label: '단계', value: o.stage_label },
          { label: '성공 확률 (%)', value: `${o.probability}%` },
          { label: o.is_closed ? '종료일' : '예상 마감일', value: fmtDateSf(o.close_date) },
          { label: '기회 소유자', value: ownerOf(o) },
        ]}>
        {w && (
          <>
            <button className="btn-secondary" onClick={() => setEditing(true)}>편집</button>
            <button className="btn-secondary" style={{ color: 'var(--danger)' }} onClick={del}>삭제</button>
          </>
        )}
      </RecordHeader>

      <div className="card mb-3 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-[260px] flex-1"><StagePath stages={meta.stages} stage={o.stage} onPick={w ? pick : null} busy={busy} /></div>
          {w && next && <button className="btn-primary whitespace-nowrap" disabled={busy} onClick={() => pick(next.key)}>✓ 단계 완료로 표시 — {next.label}</button>}
        </div>
        {o.is_closed && <div className="mt-2 text-[12.5px] text-slate-500">마감된 기회입니다 ({o.stage_label}){o.stage === 'lost' && o.lost_reason ? ` · 실주 사유: ${o.lost_reason}` : ''}. 앞 단계를 누르면 다시 진행합니다.</div>}
      </div>

      <div className="mb-3 grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card p-0">
          <Tabs value={tab} onChange={setTab}
            tabs={[['detail', '세부 정보'], ['products', `제품 (${o.lines.length})`], ['activities', `활동${acts == null ? '' : ` (${acts})`}`], ['history', '단계 이력']]} />
          {tab === 'detail' && (
            <div className="grid grid-cols-2 gap-x-4 gap-y-2 p-4 sm:gap-x-6">
              <Field label="기회 이름">{o.name}</Field>
              <Field label="업체명">{account}</Field>
              <Field label="연락처">{o.contact_id && <Link className="text-info hover:underline" to={`/sales/contacts/${o.contact_id}`}>{o.contact_name}</Link>}</Field>
              <Field label="기회 통화">{o.currency}</Field>
              <Field label="금액">{moneySf(o.amount, o.currency)}</Field>
              <Field label="성공 확률">{o.probability}%</Field>
              <Field label={o.is_closed ? '종료일' : '예상 마감일'}>{fmtDateSf(o.close_date)}</Field>
              <Field label="단계">{o.stage_label}</Field>
              <Field label="기회 소유자">{ownerOf(o)}{!o.owner_name && o.sf_owner_name && <span className="text-slate-500"> (Salesforce 소유자, 이 앱에는 담당자 없음)</span>}</Field>
              <Field label="경로">{o.source}</Field>
              <Field label="다음 할 일" wide>{o.next_step}</Field>
              <Field label="설명" wide>{o.description}</Field>
              <Field label="생성 일자">{fmtDateTimeSf(o.created_at)}</Field>
              <Field label="최종 수정">{fmtDateTimeSf(o.updated_at ?? o.created_at)}</Field>
            </div>
          )}
          {tab === 'products' && <div className="p-4"><OppLines o={o} onSaved={load} /></div>}
          {tab === 'activities' && <div className="[&>.card]:border-0 [&>.card]:shadow-none"><ActivityPanel link={{ opportunity_id: o.id }} mail={{ pick: { customer_id: o.customer_id }, subject: o.name }} onChange={loadActs} /></div>}
          {tab === 'history' && (
            <ul className="px-4 py-2 text-[13px]">
              {hist.map((h) => (
                <li key={h.id} className="flex flex-wrap items-center gap-x-2 border-b py-2 last:border-0" style={{ borderColor: 'var(--border)' }}>
                  <b className="font-semibold">{h.from_label ? `${h.from_label} → ${h.to_label}` : `${h.to_label} (새로 등록)`}</b>
                  {h.note && <span className="text-slate-500">· {h.note}</span>}
                  <span className="ml-auto text-slate-500">{h.user_name} · {fmtDateTimeSf(h.created_at)}</span>
                </li>
              ))}
              {!hist.length && <li><Empty>이 앱에서 단계를 바꾼 기록이 없습니다. Salesforce 의 단계 이력은 백업에 없어 옮기지 못했습니다.</Empty></li>}
            </ul>
          )}
        </div>
        <div className="space-y-3">
          {w && <StageForm key={o.stage} o={o} stages={meta.stages} busy={busy} onPick={pick} />}
          <QuoteSection params={{ opportunity_id: o.id }} newLink={`/sales/quotes/new?customer_id=${o.customer_id}&opportunity_id=${o.id}${o.contact_id ? `&contact_id=${o.contact_id}` : ''}`} />
        </div>
      </div>
      <div className="space-y-3">
        <FileSection type="opportunity" id={o.id} />
        <PostPanel type="opportunity" id={o.id} />
      </div>
      {editing && <OppForm meta={meta} opp={o} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); load() }} />}
    </>
  )
}

// 오른쪽 '단계 변경' 묶음
function StageForm({ o, stages, busy, onPick }) {
  const [stage, setStage] = useState(o.stage)
  const [reason, setReason] = useState('')
  return (
    <form className="card space-y-2" onSubmit={(e) => { e.preventDefault(); onPick(stage, reason.trim()) }}>
      <h3 className="text-[14px] font-bold">단계 변경</h3>
      <select className="input" aria-label="단계" value={stage} onChange={(e) => setStage(e.target.value)}>
        {stages.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
      </select>
      {stage === 'lost' && o.stage !== 'lost' && <input className="input" aria-label="실주 사유" placeholder="실주 사유 * (예: 가격, 경쟁사 선정)" maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />}
      <button className="btn-primary w-full justify-center" disabled={busy || stage === o.stage || (stage === 'lost' && !reason.trim())}>변경</button>
      <p className="text-[12px] text-slate-500">바꿀 때마다 '단계 이력' 탭에 남습니다.</p>
    </form>
  )
}

// 영업기회 제품 품목: 무엇을 몇 개·얼마에 팔려는지. 품목이 있으면 영업기회 금액 = 품목 합계, 새 견적에 그대로 불러옴
const OPP_BODY = ['name', 'customer_id', 'contact_id', 'stage', 'currency', 'probability', 'close_date', 'source', 'next_step', 'description', 'lost_reason', 'owner_id', 'amount']
function OppLines({ o, onSaved }) {
  const { can } = useAuth()
  const [lines, setLines] = useState(null) // null = 보기
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const edit = () => {
    setError('')
    setLines(o.lines.length ? o.lines.map((l) => ({ material: l.material, quantity: String(l.quantity), unit_price: String(l.unit_price), note: l.note || '' }))
      : [{ material: null, quantity: '', unit_price: '', note: '' }])
  }
  const save = async () => {
    const ready = lines.filter((l) => l.material)
    if (ready.some((l) => !(Number(l.quantity) > 0))) return setError('제품마다 수량을 넣으세요.')
    setBusy(true)
    setError('')
    try {
      const body = Object.fromEntries(OPP_BODY.map((k) => [k, o[k]]))
      body.lines = ready.map((l) => ({ material_id: l.material.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price) || 0, note: l.note || null }))
      onSaved(await api(`/sales/opportunities/${o.id}`, { method: 'PUT', body }))
      setLines(null)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const total = (lines ?? []).filter((l) => l.material).reduce((t, l) => t + lineAmount(l, o.currency), 0)
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-[12px] text-slate-500">{o.lines.length ? '금액 = 품목 합계' : '넣으면 금액이 품목 합계로 바뀌고, 새 견적에 그대로 들어갑니다'}</span>
        {can('sales.write') && <button className="btn-secondary ml-auto" onClick={edit}>{o.lines.length ? '품목 수정' : '+ 제품 넣기'}</button>}
      </div>
      {lines && (
        <Modal title={`제품 품목 — ${o.name}`} wide onClose={() => setLines(null)}>
          <LineEditor lines={lines} setLines={setLines} currency={o.currency} customerId={o.customer_id} discount={false} />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-[13px]">합계 <b>{money(total, o.currency)}</b> <span className="text-slate-500">= 기회 금액</span></span>
            {error && <span className="text-sm text-red-600">{error}</span>}
            {o.lines.length > 0 && <button className="ml-auto text-[12.5px] text-red-600 hover:underline" onClick={() => setLines([])}>품목 모두 지우기</button>}
            <button className={`btn-secondary ${o.lines.length ? '' : 'ml-auto'}`} onClick={() => setLines(null)}>취소</button>
            <button className="btn-primary" disabled={busy} onClick={save}>저장</button>
          </div>
          {o.lines.length > 0 && <p className="mt-1 text-[11.5px] text-slate-500">품목을 모두 지우고 저장하면 금액은 지금 금액 그대로 남고, 그다음부터 직접 고칠 수 있습니다.</p>}
        </Modal>
      )}
      {o.lines.length ? (
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>제품</th><th className="text-right">수량</th><th className="text-right">단가</th><th className="text-right">금액</th><th>비고</th></tr></thead>
            <tbody>
              {o.lines.map((l) => (
                <tr key={l.id}>
                  <td><Link className="text-blue-700 hover:underline" to={`/sales/products/${l.material_id}`}>{matLabel(l.material)}</Link></td>
                  <td className="text-right">{fmtQty(l.quantity)} {l.material.unit}</td>
                  <td className="text-right">{money(l.unit_price, o.currency)}</td>
                  <td className="text-right">{money(l.amount, o.currency)}</td>
                  <td>{l.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <Empty>넣은 제품이 없습니다.</Empty>}
    </div>
  )
}
