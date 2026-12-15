import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete, fmtQty } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import Pager, { remember, usePaged } from '../components/Pager'
import ActivityPanel from './Activities'
import { matLabel } from './Products'
import { LineEditor, QuoteSection, lineAmount } from './Quotes'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { monthEnd, shiftMonth, thisMonth } from '../time'
import {
  Empty, Field, ListHeader, OwnerSelect, OwnerOptions, Pills, RecordHeader, StageBadge, StagePath, addDays, askLostReason, fmtDate, money, moneys,
  urlQ, useAccountOptions, useMeta, useOwnerFilter,
} from './common'

// 단계 바꾸기 (실주면 사유를 물음). 바뀐 영업기회를 돌려주고, 취소하면 null
async function moveStage(o, stage) {
  let lost_reason = null
  if (stage === 'lost') {
    lost_reason = askLostReason()
    if (!lost_reason) return null
  }
  return api(`/sales/opportunities/${o.id}/stage`, { method: 'POST', body: { stage, lost_reason } })
}

export function OppList() {
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [owner, setOwner] = useOwnerFilter('opps')
  const [view, setViewState] = useState(() => (urlQ() ? 'list' : null) ?? remember.get('sales-opp-view') ?? (window.matchMedia('(max-width: 767px)').matches ? 'list' : 'kanban'))
  const setView = (v) => { remember.set('sales-opp-view', v); setViewState(v) }
  const [status, setStatus] = useState(() => (urlQ() ? 'all' : 'open'))
  const [due, setDue] = useState('')
  const [q, setQ] = useState(urlQ)
  const [rows, setRows] = useState([])
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  // 마감일로 좁히기 (칸반·목록 모두)
  const tm = thisMonth()
  const dueOk = (o) => {
    const d = fmtDate(o.close_date)
    if (due === 'late') return !o.is_closed && d < addDays(0)
    if (due === 'this') return d.startsWith(tm)
    if (due === 'next') return d.startsWith(shiftMonth(tm, 1)) && d <= monthEnd(shiftMonth(tm, 1))
    return true
  }
  const shown = rows.filter(dueOk)
  const pg = usePaged(shown, 20, 'sales-opps')
  // 칸반은 진행 중 + 최근 90일 안에 종료된 건
  const load = () => {
    const params = { q, owner_id: owner }
    if (view === 'kanban') return api('/sales/opportunities', { params }).then((r) => {
      const since = addDays(-90)
      setRows(r.filter((o) => !o.is_closed || fmtDate(o.close_date) >= since))
    }).catch((e) => setError(e.message))
    return api('/sales/opportunities', { params: { ...params, status: status === 'all' ? '' : status } }).then(setRows).catch((e) => setError(e.message))
  }
  useEffect(() => { load() }, [owner, status, view])

  return (
    <>
      <ListHeader type="opportunity" title={view === 'kanban' ? '파이프라인' : { open: '진행 중인 영업기회', won: '수주한 영업기회', lost: '실주한 영업기회', all: '전체 영업기회' }[status]}>
        <div className="flex overflow-hidden rounded-md border" style={{ borderColor: 'var(--border)' }}>
          {[['kanban', 'columns', '칸반 보드'], ['list', 'list', '목록']].map(([k, icon, label]) => (
            <button key={k} type="button" title={label} onClick={() => setView(k)}
              className={`flex items-center gap-1 px-2.5 py-1.5 text-[12.5px] ${view === k ? 'bg-[#E3E8EE] font-semibold' : 'text-slate-500 hover:bg-[#F1F4F7]'}`}>
              <Icon name={icon} className="h-4 w-4" />{label}
            </button>
          ))}
        </div>
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 영업기회</button>}
      </ListHeader>

      <form className="card mb-3 flex flex-wrap items-center gap-2 px-4 py-2.5" onSubmit={(e) => { e.preventDefault(); load() }}>
        <span className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{shown.length}건</span>
        <Pills tabs={[['', '모든 마감일'], ['this', '이번 달'], ['next', '다음 달'], ['late', '마감일 지남']]} value={due} onChange={setDue} />
        <div className="ml-auto flex flex-wrap gap-2">
          {view === 'list' && (
            <select className="input w-[110px]" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="open">진행 중</option><option value="won">수주</option><option value="lost">실주</option><option value="all">전체</option>
            </select>
          )}
          <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
          <input className="input w-[220px]" placeholder="영업기회·거래처 검색 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
      </form>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}

      {view === 'kanban' ? (
        meta && <Kanban rows={shown} stages={meta.stages} onMoved={load} canEdit={can('sales.write')} />
      ) : (
        <div className="card p-0">
          <div className="overflow-x-auto">
            <table className="table">
              <thead><tr><th>영업기회명</th><th>거래처</th><th>단계</th><th className="text-right">금액</th><th className="text-right">확률</th><th>마감일</th><th>다음 할 일</th><th>담당</th></tr></thead>
              <tbody>
                {pg.rows.map((o) => (
                  <tr key={o.id} className="cursor-pointer" onClick={() => navigate(`/sales/opportunities/${o.id}`)}>
                    <td className="font-semibold text-blue-700">{o.name}</td>
                    <td>{o.customer_name}</td>
                    <td><StageBadge o={o} /></td>
                    <td className="text-right">{money(o.amount, o.currency)}</td>
                    <td className="text-right">{o.probability}%</td>
                    <td className={`whitespace-nowrap ${!o.is_closed && fmtDate(o.close_date) < addDays(0) ? 'font-semibold text-red-600' : ''}`}>{fmtDate(o.close_date)}</td>
                    <td className="max-w-[220px] truncate">{o.next_step}</td>
                    <td>{o.owner_name}</td>
                  </tr>
                ))}
                {!shown.length && <tr><td colSpan={8}><Empty>영업기회가 없습니다.</Empty></td></tr>}
              </tbody>
            </table>
          </div>
          <div className="px-4 pb-2"><Pager pg={pg} /></div>
        </div>
      )}
      {creating && <OppForm meta={meta} onClose={() => setCreating(false)} onSaved={(o) => navigate(`/sales/opportunities/${o.id}`)} />}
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
    <Modal title={opp ? `영업기회 수정 — ${opp.name}` : '새 영업기회'} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label">영업기회명 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus placeholder="예: 2027년 A 모듈 연간 공급" /></div>
        <div><label className="label">거래처 *</label>
          <select className="input" value={f.customer_id} onChange={set('customer_id')}>
            <option value="">거래처 선택</option>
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
        <div><label className="label">확률 (%)</label>
          <input className="input" type="number" min="0" max="100" value={f.probability} onChange={set('probability')}
            placeholder={stage ? `단계 기본 ${stage.probability}` : ''} disabled={stage?.closed} />
        </div>
        <div><label className="label">예상 금액</label>
          {opp?.lines?.length ? <div className="input bg-slate-50 text-slate-600">{money(opp.amount, f.currency)} <span className="text-[11.5px]">(제품 품목 합계)</span></div>
            : <input className="input" type="number" min="0" step="any" value={f.amount} onChange={set('amount')} />}</div>
        <div><label className="label">통화</label>
          <select className="input" value={f.currency} onChange={set('currency')}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div><label className="label">{stage?.closed ? '종료일 *' : '마감 예정일 *'}</label><input className="input" type="date" value={fmtDate(f.close_date)} onChange={set('close_date')} /></div>
        <div><label className="label">담당 영업</label>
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
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = () => api(`/sales/opportunities/${id}`).then(setO).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!o || !meta) return <div className="p-4 text-slate-500">불러오는 중…</div>

  const open = meta.stages.filter((s) => !s.closed)
  const next = open[open.findIndex((s) => s.key === o.stage) + 1]
  const pick = async (stage) => {
    if (stage === o.stage) return
    const label = meta.stages.find((s) => s.key === stage)?.label
    if (stage !== 'lost' && !window.confirm(`단계를 '${label}'(으)로 바꿀까요?`)) return
    setBusy(true)
    try {
      const r = await moveStage(o, stage)
      if (r) setO(r)
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const del = async () => { if (await confirmDelete(`영업기회 '${o.name}'`, `/sales/opportunities/${o.id}`)) navigate('/sales/opportunities') }

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/opportunities">영업기회</Link> ›</div>
      <RecordHeader type="opportunity" title={o.name}
        fields={[
          { label: '거래처', value: <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${o.customer_id}`}>{o.customer_name}</Link> },
          { label: '금액', value: money(o.amount, o.currency) },
          { label: o.is_closed ? '종료일' : '마감 예정일', value: fmtDate(o.close_date) },
          { label: '확률', value: `${o.probability}%` },
          { label: '담당 영업', value: o.owner_name },
        ]}>
        {can('sales.write') && (
          <>
            <button className="btn-secondary" onClick={del}>삭제</button>
            <button className="btn-primary" onClick={() => setEditing(true)}>수정</button>
          </>
        )}
      </RecordHeader>

      <div className="card mb-3 px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="min-w-[300px] flex-1"><StagePath stages={meta.stages} stage={o.stage} onPick={can('sales.write') ? pick : null} busy={busy} /></div>
          {can('sales.write') && (o.is_closed ? (
            <button className="btn-secondary" disabled={busy} onClick={() => pick(open[open.length - 1].key)}>다시 진행</button>
          ) : (
            <>
              {next && <button className="btn-secondary" disabled={busy} onClick={() => pick(next.key)}>다음 단계로 ({next.label})</button>}
              <button className="btn-secondary" disabled={busy} onClick={() => pick('lost')} style={{ color: 'var(--danger)' }}>실주</button>
              <button className="btn-primary" disabled={busy} onClick={() => pick('won')}>수주</button>
            </>
          ))}
        </div>
        {o.stage === 'lost' && o.lost_reason && <div className="mt-2 text-[12.5px] text-red-700">실주 사유: {o.lost_reason}</div>}
      </div>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card">
          <h3 className="mb-3 text-[14px] font-bold">상세</h3>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
            <Field label="영업기회명">{o.name}</Field>
            <Field label="거래처">{o.customer_name}</Field>
            <Field label="연락처">{o.contact_id && <Link className="text-blue-700 hover:underline" to={`/sales/contacts/${o.contact_id}`}>{o.contact_name}</Link>}</Field>
            <Field label="단계"><StageBadge o={o} /></Field>
            <Field label="예상 금액">{money(o.amount, o.currency)}</Field>
            <Field label="확률">{o.probability}%</Field>
            <Field label={o.is_closed ? '종료일' : '마감 예정일'}>{fmtDate(o.close_date)}</Field>
            <Field label="담당 영업">{o.owner_name}</Field>
            <Field label="경로">{o.source}</Field>
            <Field label="다음 할 일">{o.next_step}</Field>
            <Field label="설명" wide>{o.description}</Field>
            <Field label="등록일">{fmtDate(o.created_at)}</Field>
            <Field label="최근 수정">{fmtDate(o.updated_at)}</Field>
          </div>
          <OppLines o={o} onSaved={setO} />
        </div>
        <div className="space-y-3">
          <QuoteSection params={{ opportunity_id: o.id }} newLink={`/sales/quotes/new?customer_id=${o.customer_id}&opportunity_id=${o.id}${o.contact_id ? `&contact_id=${o.contact_id}` : ''}`} />
          <ActivityPanel link={{ opportunity_id: o.id }} mail={{ pick: { customer_id: o.customer_id }, subject: o.name }} />
          <FileSection type="opportunity" id={o.id} />
          <PostPanel type="opportunity" id={o.id} />
        </div>
      </div>
      {editing && <OppForm meta={meta} opp={o} onClose={() => setEditing(false)} onSaved={(r) => { setEditing(false); setO(r) }} />}
    </>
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
    <div className="mt-4 border-t pt-3">
      <div className="mb-2 flex items-center gap-2">
        <h3 className="text-[14px] font-bold">제품</h3>
        <span className="text-[12px] text-slate-500">{o.lines.length ? '금액 = 품목 합계' : '넣으면 금액이 품목 합계로 바뀌고, 새 견적에 그대로 들어갑니다'}</span>
        {can('sales.write') && <button className="btn-secondary ml-auto" onClick={edit}>{o.lines.length ? '품목 수정' : '+ 제품 넣기'}</button>}
      </div>
      {lines && (
        <Modal title={`제품 품목 — ${o.name}`} wide onClose={() => setLines(null)}>
          <LineEditor lines={lines} setLines={setLines} currency={o.currency} customerId={o.customer_id} discount={false} />
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <span className="text-[13px]">합계 <b>{money(total, o.currency)}</b> <span className="text-slate-500">= 영업기회 금액</span></span>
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
