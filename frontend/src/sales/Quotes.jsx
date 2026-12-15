import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, fmtDateTime, fmtQty, openFile } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { matLabel, ProductPicker } from './Products'
import {
  Empty, Facts, ListHeader, OwnerSelect, Pills, QuoteBadge, RecordHeader, Section, addDays, fmtDate, money,
  todayStr, urlQ, useAccountOptions, useMeta, useOwnerFilter,
} from './common'
import { LastPriceHint, useLastPrices } from './Insight'
import ExportDocs from './ExportDocs'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'

const STATUS_TABS = [['open', '진행 중'], ['draft', '작성중'], ['sent', '발송'], ['accepted', '수주'], ['rejected', '거절'], ['', '전체'], ['approval', '할인 승인 대기']]

// 금액 계산 (서버와 같게: 원·엔은 원 단위, 그 외 0.01 반올림)
const round = (v, cur) => (cur === 'KRW' || cur === 'JPY' ? Math.round(v) : Math.round(v * 100) / 100)
export const lineAmount = (l, cur) => round((Number(l.quantity) || 0) * (Number(l.unit_price) || 0) * (100 - (Number(l.discount_pct) || 0)) / 100, cur)

export function QuoteList() {
  const navigate = useNavigate()
  const meta = useMeta()
  const { can } = useAuth()
  const [owner, setOwner] = useOwnerFilter('sales-quotes')
  const [status, setStatus] = useState(() => (urlQ() ? '' : 'open'))
  const [q, setQ] = useState(urlQ)
  const [rows, setRows] = useState([])
  const pg = usePaged(rows, 20, 'sales-quotes')
  const load = () => api('/sales/quotes', { params: status === 'approval' ? { q, approval: 'pending' } : { q, status, owner_id: owner } }).then(setRows)
  useEffect(() => { load() }, [status, owner])
  const sum = rows.reduce((m, r) => ({ ...m, [r.currency]: (m[r.currency] ?? 0) + r.subtotal }), {})
  return (
    <>
      <ListHeader type="quote" title="견적">
        {can('sales.write') && <button className="btn-primary" onClick={() => navigate('/sales/quotes/new')}>새 견적</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <Pills tabs={STATUS_TABS} value={status} onChange={setStatus} />
          <span className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{rows.length}건 · 공급가액 {Object.entries(sum).map(([c, v]) => money(v, c)).join(' · ') || 0}</span>
          <div className="ml-auto flex gap-2">
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
            <input className="input w-[220px]" placeholder="번호·건명·거래처 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>견적번호</th><th>견적일</th><th>거래처</th><th>건명</th><th>상태</th><th className="text-right">공급가액</th><th>유효기간</th><th>담당</th></tr></thead>
            <tbody>
              {pg.rows.map((r) => (
                <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/quotes/${r.id}`)}>
                  <td className="whitespace-nowrap font-mono text-xs text-blue-700">{r.quote_no}</td>
                  <td className="whitespace-nowrap">{fmtDate(r.quote_date)}</td>
                  <td>{r.customer_name}</td>
                  <td>{r.title}{r.opportunity_name && <div className="text-[11.5px] text-slate-500">{r.opportunity_name}</div>}</td>
                  <td className="whitespace-nowrap"><QuoteBadge q={r} /></td>
                  <td className="whitespace-nowrap text-right">{money(r.subtotal, r.currency)}</td>
                  <td className="whitespace-nowrap">{fmtDate(r.valid_until)}</td>
                  <td>{r.owner_name}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={8}><Empty>견적이 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
    </>
  )
}

// 품목 표 편집 (견적: 할인율 있음, 수주: 없음)
// cost: 원가 단가 칸 (견적만). 고객에게 보내는 서류에는 나오지 않는다
export function LineEditor({ lines, setLines, currency, customerId, discount = true, cost = false }) {
  const [picking, setPicking] = useState(null) // 고르는 줄 번호 (-1 = 새 줄)
  const set = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const last = useLastPrices(customerId, [...new Set(lines.filter((l) => l.material).map((l) => l.material.id))])
  const pick = async (m) => {
    const i = picking
    setPicking(null)
    let price = ''
    try {
      const r = await api('/sales/price', { params: { material_id: m.id, currency, customer_id: customerId || '' } })
      price = r.unit_price != null ? String(r.unit_price) : ''
    } catch { /* 단가 제안 없음 */ }
    // 원가는 같은 제품·같은 통화로 가장 최근에 적은 값을 제안
    let cp = ''
    if (cost) {
      try {
        const c = await api('/sales/cost', { params: { material_id: m.id, currency } })
        cp = c ? String(c.cost_price) : ''
      } catch { /* 원가 제안 없음 */ }
    }
    const row = { material: m, quantity: '', unit_price: price, discount_pct: '', cost_price: cp, note: '' }
    if (i < 0) setLines([...lines.filter((l) => l.material), row])
    else set(i, { material: m, unit_price: price || lines[i].unit_price, ...(cost ? { cost_price: cp } : {}) })
  }
  return (
    <>
      <div className="overflow-x-auto">
        <table className="table table-keep">
          <thead>
            <tr><th className="w-8">#</th><th>제품</th><th className="w-24 text-right">수량</th><th className="w-32 text-right">단가 ({currency})</th>
              {discount && <th className="w-20 text-right">할인 %</th>}<th className="w-32 text-right">금액</th>
              {cost && <th className="w-28 text-right" title="사내용. 견적서·수출 서류에는 나오지 않습니다">원가 단가</th>}<th>비고</th><th className="w-10" /></tr>
          </thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td className="min-w-[180px]">
                  <button type="button" className={`text-left ${l.material ? 'text-blue-700 hover:underline' : 'text-slate-400'}`} onClick={() => setPicking(i)}>
                    {l.material ? matLabel(l.material) : '제품 고르기…'}
                  </button>
                </td>
                <td><input className="input text-right" type="number" step="any" min="0" value={l.quantity} onChange={(e) => set(i, { quantity: e.target.value })} /></td>
                <td><input className="input text-right" type="number" step="any" min="0" value={l.unit_price} onChange={(e) => set(i, { unit_price: e.target.value })} />
                  {l.material && <LastPriceHint info={last[l.material.id]} currency={currency} onApply={(v) => set(i, { unit_price: v })} />}</td>
                {discount && <td><input className="input text-right" type="number" step="any" min="0" max="100" value={l.discount_pct} onChange={(e) => set(i, { discount_pct: e.target.value })} /></td>}
                <td className="text-right">{money(lineAmount(l, currency), currency)}</td>
                {cost && <td><input className="input text-right" type="number" step="any" min="0" placeholder="모르면 비움" value={l.cost_price ?? ''} onChange={(e) => set(i, { cost_price: e.target.value })} /></td>}
                <td><input className="input" value={l.note} onChange={(e) => set(i, { note: e.target.value })} /></td>
                <td>{lines.length > 1 && <button type="button" className="text-xs text-red-600 hover:underline" onClick={() => setLines(lines.filter((_, j) => j !== i))}>삭제</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className="btn-secondary mt-2" onClick={() => setPicking(-1)}>+ 제품 추가</button>
      {picking !== null && <ProductPicker onPick={pick} onClose={() => setPicking(null)} />}
    </>
  )
}

export function Totals({ lines, currency, taxRate }) {
  const sub = lines.reduce((t, l) => t + lineAmount(l, currency), 0)
  const tax = round(sub * (Number(taxRate) || 0) / 100, currency)
  return (
    <div className="ml-auto w-72 space-y-1 text-[13px]">
      <div className="flex justify-between"><span className="text-slate-500">공급가액</span><span>{money(sub, currency)}</span></div>
      <div className="flex justify-between"><span className="text-slate-500">부가세 ({Number(taxRate) || 0}%)</span><span>{money(tax, currency)}</span></div>
      <div className="flex justify-between border-t pt-1 text-[14.5px] font-bold"><span>합계</span><span>{money(sub + tax, currency)}</span></div>
    </div>
  )
}

// 원가·마진: 원가를 모르는 줄이 하나라도 있으면 계산하지 않는다 (일부만 더하면 마진이 부풀려짐)
export function marginOf(lines, cur) {
  const ls = lines.filter((l) => l.material)
  if (!ls.length || ls.some((l) => l.cost_price === '' || l.cost_price == null)) return null
  const sub = ls.reduce((t, l) => t + lineAmount(l, cur), 0)
  const cost = ls.reduce((t, l) => t + round((Number(l.quantity) || 0) * Number(l.cost_price), cur), 0)
  return { cost, margin: sub - cost, pct: sub ? Math.round(((sub - cost) * 1000) / sub) / 10 : null }
}

export const Margin = ({ m, cur }) => (
  <div className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>
    <span className="mr-1 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-semibold">사내용</span>
    {m ? <>원가 {money(m.cost, cur)} · 마진 <b style={{ color: m.margin < 0 ? 'var(--danger)' : 'var(--ok)' }}>{money(m.margin, cur)}{m.pct != null && ` (${m.pct}%)`}</b></>
      : '원가를 모두 넣으면 마진이 나옵니다.'}
  </div>
)

const toLine = (l) => ({ id: l.id, material: l.material, quantity: String(l.quantity), unit_price: String(l.unit_price),
  discount_pct: l.discount_pct ? String(l.discount_pct) : '', cost_price: l.cost_price != null ? String(l.cost_price) : '', note: l.note || '' })
const emptyLine = () => ({ material: null, quantity: '', unit_price: '', discount_pct: '', cost_price: '', note: '' })

export function QuoteForm() {
  const { id } = useParams()
  const [sp] = useSearchParams()
  const navigate = useNavigate()
  const meta = useMeta()
  const { user } = useAuth()
  const accounts = useAccountOptions()
  const [f, setF] = useState(null)
  const [lines, setLines] = useState([emptyLine()])
  const [contacts, setContacts] = useState([])
  const [opps, setOpps] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [status, setStatus] = useState('draft')

  useEffect(() => {
    if (id) {
      api(`/sales/quotes/${id}`).then((x) => {
        setStatus(x.status)
        setF({ customer_id: String(x.customer_id), contact_id: x.contact_id ? String(x.contact_id) : '', opportunity_id: x.opportunity_id ? String(x.opportunity_id) : '',
          title: x.title || '', quote_date: x.quote_date, valid_until: x.valid_until || '', currency: x.currency, tax_rate: String(x.tax_rate),
          delivery_terms: x.delivery_terms || '', payment_terms: x.payment_terms || '', note: x.note || '', owner_id: x.owner_id ? String(x.owner_id) : '' })
        setLines(x.lines.map(toLine))
      }).catch((e) => setError(e.message))
    } else {
      setF({ customer_id: sp.get('customer_id') || '', contact_id: sp.get('contact_id') || '', opportunity_id: sp.get('opportunity_id') || '',
        title: '', quote_date: todayStr(), valid_until: addDays(30), currency: 'KRW', tax_rate: '',
        delivery_terms: '', payment_terms: '', note: '', owner_id: user?.role === 'sales' ? String(user.id) : '' })
      // 영업기회에서 만들면 그 영업기회의 제품 품목·통화를 그대로
      const oid = sp.get('opportunity_id')
      if (oid) api(`/sales/opportunities/${oid}`).then((o) => {
        if (!o.lines?.length) return
        setF((x) => ({ ...x, currency: o.currency, title: x.title || o.name }))
        setLines(o.lines.map((l) => ({ material: l.material, quantity: String(l.quantity), unit_price: String(l.unit_price), discount_pct: '', cost_price: '', note: l.note || '' })))
      }).catch(() => {})
    }
  }, [id])
  const cid = f?.customer_id
  useEffect(() => {
    if (!cid) { setContacts([]); setOpps([]); return }
    api('/sales/contacts', { params: { customer_id: cid } }).then(setContacts)
    api('/sales/opportunities', { params: { customer_id: cid } }).then(setOpps)
  }, [cid])
  const acct = accounts.find((a) => String(a.id) === String(cid))
  // 거래처를 고르면 통화·부가세 기본값 (해외 0%, 국내 10%)
  useEffect(() => {
    if (!acct || id) return
    setF((x) => ({ ...x, currency: x.currency === 'KRW' && acct.currency ? acct.currency : x.currency, tax_rate: x.tax_rate === '' ? (acct.is_foreign ? '0' : '10') : x.tax_rate }))
  }, [acct?.id])
  if (error && !f) return <p className="text-sm text-red-600">{error}</p>
  if (!f) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setError('')
    const ready = lines.filter((l) => l.material)
    if (!f.customer_id) return setError('거래처를 고르세요.')
    if (!ready.length) return setError('제품을 하나 이상 넣으세요.')
    if (ready.some((l) => !(Number(l.quantity) > 0) || l.unit_price === '')) return setError('제품마다 수량과 단가를 넣으세요.')
    setBusy(true)
    try {
      const body = { ...f, customer_id: Number(f.customer_id), contact_id: f.contact_id ? Number(f.contact_id) : null,
        opportunity_id: f.opportunity_id ? Number(f.opportunity_id) : null, owner_id: f.owner_id ? Number(f.owner_id) : null,
        valid_until: f.valid_until || null, tax_rate: f.tax_rate === '' ? null : Number(f.tax_rate),
        lines: ready.map((l) => ({ material_id: l.material.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price), discount_pct: Number(l.discount_pct) || 0,
          cost_price: l.cost_price === '' || l.cost_price == null ? null : Number(l.cost_price), note: l.note || null })) }
      const x = await api(id ? `/sales/quotes/${id}` : '/sales/quotes', { method: id ? 'PUT' : 'POST', body })
      navigate(`/sales/quotes/${x.id}`, { replace: !!id })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={save} className="space-y-3">
      <div className="text-[12.5px]"><Link className="text-blue-700 hover:underline" to={id ? `/sales/quotes/${id}` : '/sales/quotes'}>← {id ? '견적' : '견적 목록'}</Link></div>
      <h1 className="text-[18px] font-bold">{id ? '견적 수정' : '새 견적'}</h1>
      {id && status === 'sent' && <p className="rounded bg-amber-50 px-3 py-2 text-[12.5px] text-amber-800">이미 보낸 견적입니다. 고치면 '작성중'으로 돌아가니 다시 보내세요.</p>}
      <div className="card grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="col-span-2"><label className="label">거래처 *</label>
          <select className="input" value={f.customer_id} onChange={(e) => setF({ ...f, customer_id: e.target.value, contact_id: '', opportunity_id: '' })}>
            <option value="">고르세요</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}{a.is_foreign ? ' (해외)' : ''}</option>)}
          </select>
        </div>
        <div><label className="label">연락처 (받는 사람)</label>
          <select className="input" value={f.contact_id} onChange={set('contact_id')}>
            <option value="">-</option>
            {contacts.map((c) => <option key={c.id} value={c.id}>{c.name}{c.title ? ` ${c.title}` : ''}</option>)}
          </select>
        </div>
        <div><label className="label">영업기회</label>
          <select className="input" value={f.opportunity_id} onChange={set('opportunity_id')}>
            <option value="">-</option>
            {opps.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </div>
        <div className="col-span-2"><label className="label">건명</label><input className="input" value={f.title} onChange={set('title')} placeholder="예: 2027년 1분기 공급 견적" /></div>
        <div><label className="label">견적일 *</label><input className="input" type="date" value={f.quote_date} onChange={set('quote_date')} /></div>
        <div><label className="label">유효기간</label><input className="input" type="date" value={f.valid_until} onChange={set('valid_until')} /></div>
        <div><label className="label">통화</label>
          <select className="input" value={f.currency} onChange={set('currency')}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div><label className="label">부가세 %</label><input className="input text-right" type="number" step="any" min="0" max="100" value={f.tax_rate} onChange={set('tax_rate')} placeholder="국내 10 · 해외 0" /></div>
        <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank="(없음)" /></div>
        <div />
        <div className="col-span-2"><label className="label">납기 조건</label><input className="input" value={f.delivery_terms} onChange={set('delivery_terms')} placeholder="예: 발주 후 4주" /></div>
        <div className="col-span-2"><label className="label">결제 조건</label><input className="input" value={f.payment_terms} onChange={set('payment_terms')} placeholder="예: 월말 마감 60일" /></div>
        <div className="col-span-2 md:col-span-4"><label className="label">비고 (견적서에 인쇄)</label><textarea className="input" rows={2} value={f.note} onChange={set('note')} /></div>
      </div>
      <div className="card">
        <h2 className="mb-2 text-[14px] font-bold">품목</h2>
        <LineEditor lines={lines} setLines={setLines} currency={f.currency} customerId={f.customer_id} cost />
        <div className="mt-3 flex flex-wrap items-start gap-3"><Margin m={marginOf(lines, f.currency)} cur={f.currency} /><Totals lines={lines.filter((l) => l.material)} currency={f.currency} taxRate={f.tax_rate === '' ? (acct?.is_foreign ? 0 : 10) : f.tax_rate} /></div>
        {meta?.discount_approval_pct > 0 && lines.some((l) => Number(l.discount_pct) >= meta.discount_approval_pct) && (
          <p className="mt-2 rounded bg-orange-50 px-3 py-2 text-[12.5px] text-orange-800">
            할인율 {meta.discount_approval_pct}% 이상인 품목이 있어 발송·수주 전에 관리자 승인이 필요합니다. 저장한 뒤 [승인 요청]을 누르세요.
          </p>
        )}
      </div>
      {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={() => navigate(-1)}>취소</button>
        <button className="btn-primary" disabled={busy}>{busy ? '저장 중…' : '저장'}</button>
      </div>
    </form>
  )
}

export function QuoteDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const [x, setX] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // 'mail' | 'accept'
  const [busy, setBusy] = useState(false)
  const load = () => api(`/sales/quotes/${id}`).then(setX).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error && !x) return <p className="text-sm text-red-600">{error}</p>
  if (!x) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const w = can('sales.write')
  const open = x.status === 'draft' || x.status === 'sent'
  const act = async (path, body, after) => {
    setBusy(true)
    try {
      const r = await api(`/sales/quotes/${id}/${path}`, { method: 'POST', body })
      after ? after(r) : setX(r)
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const reject = () => {
    const reason = window.prompt('거절 사유를 입력하세요. (예: 가격, 납기, 경쟁사 선정)')
    if (reason?.trim()) act('reject', { reason: reason.trim() })
  }
  const del = async () => {
    if (!window.confirm(`견적 ${x.quote_no} 를 삭제할까요?`)) return
    try {
      await api(`/sales/quotes/${id}`, { method: 'DELETE' })
      navigate('/sales/quotes', { replace: true })
    } catch (e) {
      alert(e.message)
    }
  }
  const requestApproval = () => {
    const note = window.prompt(`최대 할인율 ${x.max_discount}% — 승인 요청 사유를 입력하세요. (비워도 됩니다)`, '')
    if (note !== null) act('request-approval', { note: note.trim() || null })
  }
  const approve = () => {
    const note = window.prompt(`할인 ${x.max_discount}%를 승인합니다. 의견이 있으면 입력하세요.`, '')
    if (note !== null) act('approve', { note: note.trim() || null })
  }
  const rejectApproval = () => {
    const reason = window.prompt('반려 사유를 입력하세요. (예: 할인 10%까지만)')
    if (reason?.trim()) act('reject-approval', { reason: reason.trim() })
  }
  const pdf = (lang) => openFile(`/sales/quotes/${id}/pdf${lang ? `?lang=${lang}` : ''}`).catch((e) => alert(e.message))
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/quotes">견적</Link> ›</div>
      <RecordHeader type="quote" title={`${x.quote_no}${x.title ? ` · ${x.title}` : ''}`} sub={<QuoteBadge q={x} />}
        fields={[
          { label: '거래처', value: <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${x.customer_id}`}>{x.customer_name}</Link> },
          { label: '합계', value: money(x.total, x.currency) },
          { label: '견적일', value: fmtDate(x.quote_date) },
          { label: '유효기간', value: fmtDate(x.valid_until) },
          { label: '담당', value: x.owner_name },
        ]}>
        <button className="btn-secondary" onClick={() => pdf()}>PDF</button>
        {!x.is_foreign && <button className="btn-secondary" onClick={() => pdf('en')}>영문 PDF</button>}
        {w && open && <>
          <button className="btn-secondary" onClick={() => navigate(`/sales/quotes/${id}/edit`)}>수정</button>
          {!x.approval_ok && x.approval_status !== 'pending' && <button className="btn-primary" disabled={busy} onClick={requestApproval}>승인 요청</button>}
          {x.approval_ok && <>
            <button className="btn-primary" onClick={() => setModal('mail')}>메일 발송</button>
            {x.status === 'draft' && <button className="btn-secondary" disabled={busy} onClick={() => window.confirm('메일 말고 다른 방법(직접 전달·팩스 등)으로 보냈다고 표시할까요?') && act('mark-sent')}>발송 처리</button>}
            <button className="btn-primary" style={{ background: '#1f8a5f' }} onClick={() => setModal('accept')}>수주</button>
          </>}
          <button className="btn-secondary" disabled={busy} onClick={reject}>거절</button>
        </>}
        {can('sales.manage') && x.approval_status === 'pending' && <>
          <button className="btn-primary" style={{ background: '#1f8a5f' }} disabled={busy} onClick={approve}>할인 승인</button>
          <button className="btn-secondary text-red-600" disabled={busy} onClick={rejectApproval}>반려</button>
        </>}
        {w && x.status === 'rejected' && <button className="btn-secondary" disabled={busy} onClick={() => act('reopen')}>다시 작성중으로</button>}
        {w && <button className="btn-secondary" disabled={busy} onClick={() => act('copy', null, (r) => navigate(`/sales/quotes/${r.id}`))}>복사</button>}
        {w && x.status !== 'accepted' && <button className="btn-secondary text-red-600" onClick={del}>삭제</button>}
      </RecordHeader>
      {x.status === 'accepted' && x.order && (
        <p className="mb-3 rounded bg-green-50 px-3 py-2 text-[13px] text-green-800">
          수주되었습니다 → <Link className="font-semibold underline" to={`/sales/orders/${x.order.id}`}>{x.order.order_no}</Link>
        </p>
      )}
      {x.status === 'rejected' && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-[13px] text-red-700">거절 사유: {x.reject_reason}</p>}
      {open && x.needs_approval && <ApprovalBanner x={x} />}
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
        <Section title="품목" count={x.lines.length}>
          <div className="overflow-x-auto">
            <table className="table">
              <thead><tr><th>#</th><th>제품</th><th className="text-right">수량</th><th className="text-right">단가</th><th className="text-right">할인</th><th className="text-right">금액</th><th className="text-right" title="사내용">원가 단가</th><th>비고</th></tr></thead>
              <tbody>
                {x.lines.map((l, i) => (
                  <tr key={l.id}>
                    <td>{i + 1}</td>
                    <td><Link className="text-blue-700 hover:underline" to={`/sales/products/${l.material_id}`}>{matLabel(l.material)}</Link></td>
                    <td className="text-right">{fmtQty(l.quantity)} {l.material.unit}</td>
                    <td className="text-right">{money(l.unit_price, x.currency)}</td>
                    <td className="text-right">{l.discount_pct ? `${l.discount_pct}%` : ''}</td>
                    <td className="text-right">{money(l.amount, x.currency)}</td>
                    <td className="text-right text-slate-500">{l.cost_price != null ? money(l.cost_price, x.currency) : '-'}</td>
                    <td>{l.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-start gap-3 px-4 py-3"><Margin m={x.margin == null ? null : { cost: x.cost_total, margin: x.margin, pct: x.margin_pct }} cur={x.currency} /><Totals lines={x.lines} currency={x.currency} taxRate={x.tax_rate} /></div>
        </Section>
        <ExportDocs quote={x} onChanged={load} />
        </div>
        <div className="space-y-3">
          <Section title="상세">
            <Facts rows={[['연락처', x.contact_name && `${x.contact_name}${x.contact_email ? ` <${x.contact_email}>` : ''}`],
              ['영업기회', x.opportunity_id && <Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${x.opportunity_id}`}>{x.opportunity_name}</Link>],
              ['통화·부가세', `${x.currency} · ${x.tax_rate}%`], ['납기 조건', x.delivery_terms], ['결제 조건', x.payment_terms],
              ['비고', x.note && <span className="whitespace-pre-line">{x.note}</span>], ['발송', x.sent_at && fmtDateTime(x.sent_at)],
              ['작성', fmtDateTime(x.created_at)]]} />
          </Section>
          <FileSection type="quote" id={x.id} />
          <PostPanel type="quote" id={x.id} />
        </div>
      </div>
      {modal === 'mail' && <MailModal x={x} onClose={() => setModal(null)} onSent={(r) => { setModal(null); setX(r) }} />}
      {modal === 'accept' && <AcceptModal x={x} onClose={() => setModal(null)} onDone={(r) => { setModal(null); navigate(`/sales/orders/${r.order.id}`) }} />}
    </>
  )
}

// 할인 승인 안내: 필요 · 대기 · 승인 · 반려
function ApprovalBanner({ x }) {
  const who = (n, at) => (n ? ` — ${n}${at ? ` ${fmtDateTime(at)}` : ''}` : '')
  if (x.approval_status === 'pending') {
    return <p className="mb-3 rounded bg-amber-50 px-3 py-2 text-[13px] text-amber-800">할인 {x.max_discount}% 승인 대기 중{who(x.approval_requested_by_name, x.approval_requested_at)}{x.approval_note ? ` · 사유: ${x.approval_note}` : ''}. 승인되면 발송·수주할 수 있습니다.</p>
  }
  if (x.approval_status === 'approved' && x.approval_ok) {
    return <p className="mb-3 rounded bg-green-50 px-3 py-2 text-[13px] text-green-800">할인 {x.approved_discount}%까지 승인됨{who(x.approved_by_name, x.approved_at)}{x.approval_comment ? ` · ${x.approval_comment}` : ''}</p>
  }
  if (x.approval_status === 'rejected') {
    return <p className="mb-3 rounded bg-red-50 px-3 py-2 text-[13px] text-red-700">할인 승인 반려{who(x.approved_by_name, x.approved_at)} · {x.approval_comment}. 할인을 고치고 다시 요청하거나, 기준({x.approval_threshold}%) 아래로 낮추세요.</p>
  }
  return <p className="mb-3 rounded bg-orange-50 px-3 py-2 text-[13px] text-orange-800">할인율 {x.max_discount}%는 기준({x.approval_threshold}%) 이상이라 관리자 승인이 필요합니다. [승인 요청]을 누르세요.</p>
}

function MailModal({ x, onClose, onSent }) {
  const [to, setTo] = useState(x.contact_email || '')
  const [cc, setCc] = useState('')
  const [lang, setLang] = useState(x.is_foreign ? 'en' : 'ko')
  const [subject, setSubject] = useState('')
  const [body, setBody] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const split = (s) => s.split(/[,;\s]+/).map((a) => a.trim()).filter(Boolean)
  const send = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onSent(await api(`/sales/quotes/${x.id}/send-email`, { method: 'POST', body: { to: split(to), cc: split(cc), lang, subject: subject || null, body: body || null } }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`견적서 메일 발송 · ${x.quote_no}`} onClose={busy ? () => {} : onClose}>
      <form onSubmit={send} className="space-y-3">
        <div><label className="label">받는 사람 * (여러 명은 쉼표로)</label><input className="input" value={to} onChange={(e) => setTo(e.target.value)} autoFocus /></div>
        <div><label className="label">참조</label><input className="input" value={cc} onChange={(e) => setCc(e.target.value)} /></div>
        <div><label className="label">견적서 언어</label>
          <select className="input" value={lang} onChange={(e) => setLang(e.target.value)}><option value="ko">한글 (견적서)</option><option value="en">영문 (QUOTATION)</option></select>
        </div>
        <div><label className="label">제목 (비우면 기본 문구)</label><input className="input" value={subject} onChange={(e) => setSubject(e.target.value)} /></div>
        <div><label className="label">본문 (비우면 기본 문구)</label><textarea className="input" rows={4} value={body} onChange={(e) => setBody(e.target.value)} /></div>
        <p className="text-[12px] text-slate-500">견적서 PDF({x.quote_no}.pdf)를 첨부해 보내고, 보내면 견적은 '발송' 상태가 됩니다.</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>취소</button>
          <button className="btn-primary" disabled={busy || !to.trim()}>{busy ? '보내는 중…' : '보내기'}</button>
        </div>
      </form>
    </Modal>
  )
}

function AcceptModal({ x, onClose, onDone }) {
  const [f, setF] = useState({ order_date: todayStr(), due_date: '', customer_po_no: '', note: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      onDone(await api(`/sales/quotes/${x.id}/accept`, { method: 'POST', body: { ...f, due_date: f.due_date || null } }))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={`수주 등록 · ${x.quote_no}`} onClose={busy ? () => {} : onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div><label className="label">수주일 *</label><input className="input" type="date" value={f.order_date} onChange={set('order_date')} /></div>
        <div><label className="label">납기</label><input className="input" type="date" value={f.due_date} onChange={set('due_date')} /></div>
        <div className="col-span-2"><label className="label">고객 발주번호 (PO)</label><input className="input" value={f.customer_po_no} onChange={set('customer_po_no')} /></div>
        <div className="col-span-2"><label className="label">메모</label><textarea className="input" rows={2} value={f.note} onChange={set('note')} /></div>
        <p className="col-span-2 text-[12px] text-slate-500">
          견적 품목·단가(할인 반영)로 수주를 만듭니다. 그다음은 수주 진행 화면에서 PI 발행 → 생산 → 선적 → 입금 순으로 이어집니다.
          {x.opportunity_name && <> 연결된 영업기회 '{x.opportunity_name}'은 수주(금액 {money(x.subtotal, x.currency)})로 바뀝니다.</>}
        </p>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>취소</button>
          <button className="btn-primary" disabled={busy || !f.order_date}>수주 등록</button>
        </div>
      </form>
    </Modal>
  )
}

// 거래처·영업기회 화면의 '견적' 묶음
export function QuoteSection({ params, newLink }) {
  const navigate = useNavigate()
  const { can } = useAuth()
  const [rows, setRows] = useState([])
  useEffect(() => { api('/sales/quotes', { params }).then(setRows).catch(() => {}) }, [JSON.stringify(params)])
  return (
    <Section type="quote" title="견적" count={rows.length}
      action={can('sales.write') && <button className="btn-secondary px-2 py-1 text-xs" onClick={() => navigate(newLink)}>새 견적</button>}>
      {rows.length ? (
        <table className="table">
          <tbody>
            {rows.slice(0, 10).map((r) => (
              <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/quotes/${r.id}`)}>
                <td className="font-mono text-xs text-blue-700">{r.quote_no}</td>
                <td className="whitespace-nowrap">{fmtDate(r.quote_date)}</td>
                <td><QuoteBadge q={r} /></td>
                <td className="text-right">{money(r.subtotal, r.currency)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <Empty>견적이 없습니다.</Empty>}
    </Section>
  )
}
