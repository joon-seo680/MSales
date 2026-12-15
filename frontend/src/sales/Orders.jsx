import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, fmtDateTime, fmtQty } from '../api'
import { useAuth } from '../auth'
import Pager, { usePaged } from '../components/Pager'
import { matLabel } from './Products'
import { LineEditor, Totals } from './Quotes'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { DealSteps, Installments } from './Deals'
import {
  Empty, Facts, ListHeader, OrderBadge, OwnerSelect, Pills, RecordHeader, Section, fmtDate, money, todayStr, urlQ, useAccountOptions, useMeta,
} from './common'

const TABS = [['open', '진행'], ['closed', '완료'], ['cancelled', '취소'], ['', '전체']]

export function OrderList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const [status, setStatus] = useState(() => (urlQ() ? '' : 'open'))
  const [q, setQ] = useState(urlQ)
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const pg = usePaged(rows, 20, 'sales-orders')
  const load = () => api('/sales/orders', { params: { q, status } }).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [status])
  return (
    <>
      <ListHeader type="order" title="수주">
        <Link className="btn-secondary" to="/sales/deals">진행 현황 보드</Link>
        {can('sales.write') && <button className="btn-primary" onClick={() => navigate('/sales/orders/new')}>직접 수주 등록</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <Pills tabs={TABS} value={status} onChange={setStatus} />
          <span className="text-[12.5px] text-slate-500">{rows.length}건</span>
          <input className="input ml-auto w-[240px]" placeholder="수주번호·고객 PO·거래처 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>수주번호</th><th>수주일</th><th>거래처</th><th>고객 PO</th><th>납기</th><th>진행</th><th className="text-right">공급가액</th><th>담당</th></tr></thead>
            <tbody>
              {pg.rows.map((r) => (
                <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/orders/${r.id}`)}>
                  <td className="whitespace-nowrap font-mono text-xs text-blue-700">{r.order_no}</td>
                  <td className="whitespace-nowrap">{fmtDate(r.order_date)}</td>
                  <td>{r.customer_name}</td>
                  <td>{r.customer_po_no}</td>
                  <td className={`whitespace-nowrap ${r.overdue ? 'font-semibold text-red-600' : ''}`}>{fmtDate(r.due_date)}</td>
                  <td className="whitespace-nowrap"><OrderBadge o={r} /></td>
                  <td className="whitespace-nowrap text-right">{money(r.subtotal, r.currency)}</td>
                  <td>{r.owner_name}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={8}><Empty>수주가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
    </>
  )
}

export function OrderDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const [o, setO] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => api(`/sales/orders/${id}`).then(setO).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error && !o) return <p className="text-sm text-red-600">{error}</p>
  if (!o) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const w = can('sales.write')
  const d = o.deal
  const act = async (path, ask) => {
    let body
    if (ask) {
      const reason = window.prompt(ask)
      if (!reason?.trim()) return
      body = { reason: reason.trim() }
    }
    setBusy(true)
    try {
      setO(await api(`/sales/orders/${id}/${path}`, { method: 'POST', body }))
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const started = !!d.shipped_date || d.installments.some((i) => i.paid_date)
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/orders">수주</Link> ›</div>
      <RecordHeader type="order" title={o.order_no} sub={<OrderBadge o={o} />}
        fields={[
          { label: '거래처', value: <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${o.customer_id}`}>{o.customer_name}</Link> },
          { label: '고객 PO', value: o.customer_po_no },
          { label: '수주일', value: fmtDate(o.order_date) },
          { label: '납기', value: <span className={o.overdue ? 'text-red-600' : ''}>{fmtDate(o.due_date)}</span> },
          { label: '합계', value: money(o.total, o.currency) },
          { label: '담당', value: o.owner_name },
        ]}>
        <Link className="btn-primary" to={`/sales/deals/${id}`}>진행 처리 (PI·생산·선적·입금)</Link>
        {w && o.status === 'open' && <>
          <button className="btn-secondary" onClick={() => navigate(`/sales/orders/${id}/edit`)}>수정</button>
          {started
            ? <button className="btn-secondary" disabled={busy} onClick={() => act('close', '선적·입금이 남아 있어도 이 수주를 완료합니다. 사유를 입력하세요. (예: 잔금 상계, 잔량 취소)')}>완료</button>
            : <button className="btn-secondary text-red-600" disabled={busy} onClick={() => act('cancel', '수주를 취소합니다. 사유를 입력하세요.')}>수주 취소</button>}
        </>}
        {w && o.status === 'closed' && <button className="btn-secondary" disabled={busy} onClick={() => act('reopen')}>다시 진행</button>}
      </RecordHeader>
      {o.close_reason && <p className="mb-3 rounded bg-slate-50 px-3 py-2 text-[13px] text-slate-600">{o.status_label} 사유: {o.close_reason}</p>}
      <div className="card mb-3 px-4 py-3"><DealSteps d={{ ...d, status: o.status }} /></div>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
          <Section title="품목" count={o.lines.length}>
            <div className="overflow-x-auto">
              <table className="table">
                <thead><tr><th>#</th><th>제품</th><th className="text-right">수량</th><th className="text-right">단가</th><th className="text-right">금액</th><th>비고</th></tr></thead>
                <tbody>
                  {o.lines.map((l, i) => (
                    <tr key={l.id}>
                      <td>{i + 1}</td>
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
            <div className="flex px-4 py-3"><Totals lines={o.lines} currency={o.currency} taxRate={o.tax_rate} /></div>
          </Section>
          <Section type="deal" title="입금" count={d.installments.length}><Installments d={d} currency={o.currency} /></Section>
        </div>
        <div className="space-y-3">
          <Section title="상세">
            <Facts rows={[['견적', o.quote_id && <Link className="text-blue-700 hover:underline" to={`/sales/quotes/${o.quote_id}`}>{o.quote_no}</Link>],
              ['영업기회', o.opportunity_id && <Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${o.opportunity_id}`}>{o.opportunity_name}</Link>],
              ['PI 번호', d.pi_no], ['결제조건', d.payment_term], ['통화·부가세', `${o.currency} · ${o.tax_rate}%`],
              ['메모', o.note && <span className="whitespace-pre-line">{o.note}</span>], ['등록', fmtDateTime(o.created_at)]]} />
          </Section>
          <FileSection type="order" id={o.id} />
          <PostPanel type="order" id={o.id} />
        </div>
      </div>
    </>
  )
}

export function OrderForm() {
  const { id } = useParams()
  const navigate = useNavigate()
  const meta = useMeta()
  const { user } = useAuth()
  const accounts = useAccountOptions()
  const [f, setF] = useState(null)
  const [lines, setLines] = useState([{ material: null, quantity: '', unit_price: '', note: '' }])
  const [locked, setLocked] = useState(false) // PI 를 낸 뒤에는 거래처를 못 바꾼다
  const [opps, setOpps] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (id) {
      api(`/sales/orders/${id}`).then((o) => {
        setF({ customer_id: String(o.customer_id), opportunity_id: o.opportunity_id ? String(o.opportunity_id) : '', customer_po_no: o.customer_po_no || '',
          order_date: o.order_date, due_date: o.due_date || '', currency: o.currency, tax_rate: String(o.tax_rate), note: o.note || '', owner_id: o.owner_id ? String(o.owner_id) : '' })
        setLines(o.lines.map((l) => ({ id: l.id, material: l.material, quantity: String(l.quantity), unit_price: String(l.unit_price), note: l.note || '' })))
        setLocked(!!o.deal.pi_no)
      }).catch((e) => setError(e.message))
    } else {
      setF({ customer_id: '', opportunity_id: '', customer_po_no: '', order_date: todayStr(), due_date: '', currency: 'KRW', tax_rate: '', note: '', owner_id: user?.role === 'sales' ? String(user.id) : '' })
    }
  }, [id])
  const cid = f?.customer_id
  useEffect(() => {
    if (!cid) { setOpps([]); return }
    api('/sales/opportunities', { params: { customer_id: cid } }).then(setOpps)
  }, [cid])
  const acct = accounts.find((a) => String(a.id) === String(cid))
  useEffect(() => {
    if (!acct || id) return
    setF((x) => ({ ...x, currency: acct.currency || x.currency, tax_rate: x.tax_rate === '' ? (acct.is_foreign ? '0' : '10') : x.tax_rate }))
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
      const body = { ...f, customer_id: Number(f.customer_id), opportunity_id: f.opportunity_id ? Number(f.opportunity_id) : null,
        owner_id: f.owner_id ? Number(f.owner_id) : null, due_date: f.due_date || null, tax_rate: f.tax_rate === '' ? null : Number(f.tax_rate),
        lines: ready.map((l) => ({ material_id: l.material.id, quantity: Number(l.quantity), unit_price: Number(l.unit_price), note: l.note || null })) }
      const o = await api(id ? `/sales/orders/${id}` : '/sales/orders', { method: id ? 'PUT' : 'POST', body })
      navigate(`/sales/orders/${o.id}`, { replace: !!id })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={save} className="space-y-3">
      <div className="text-[12.5px]"><Link className="text-blue-700 hover:underline" to={id ? `/sales/orders/${id}` : '/sales/orders'}>← {id ? '수주' : '수주 목록'}</Link></div>
      <h1 className="text-[18px] font-bold">{id ? '수주 수정' : '직접 수주 등록'}</h1>
      {!id && <p className="rounded bg-slate-50 px-3 py-2 text-[12.5px] text-slate-600">견적을 거친 주문은 견적 화면의 [수주]로 등록하세요. 여기는 전화·메일로 바로 받은 주문용입니다.</p>}
      <div className="card grid grid-cols-2 gap-3 md:grid-cols-4">
        <div className="col-span-2"><label className="label">거래처 *</label>
          <select className="input" value={f.customer_id} disabled={locked} title={locked ? 'PI 를 발행한 수주는 거래처를 바꿀 수 없습니다' : undefined} onChange={(e) => setF({ ...f, customer_id: e.target.value, opportunity_id: '' })}>
            <option value="">고르세요</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}{a.is_foreign ? ' (해외)' : ''}</option>)}
          </select>
        </div>
        <div><label className="label">영업기회</label>
          <select className="input" value={f.opportunity_id} onChange={set('opportunity_id')}>
            <option value="">-</option>
            {opps.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
          </select>
        </div>
        <div><label className="label">고객 발주번호 (PO)</label><input className="input" value={f.customer_po_no} onChange={set('customer_po_no')} /></div>
        <div><label className="label">수주일 *</label><input className="input" type="date" value={f.order_date} onChange={set('order_date')} /></div>
        <div><label className="label">납기</label><input className="input" type="date" value={f.due_date} onChange={set('due_date')} /></div>
        <div><label className="label">통화</label>
          <select className="input" value={f.currency} onChange={set('currency')}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div><label className="label">부가세 %</label><input className="input text-right" type="number" step="any" min="0" max="100" value={f.tax_rate} onChange={set('tax_rate')} placeholder="국내 10 · 해외 0" /></div>
        <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank="(없음)" /></div>
        <div className="col-span-2 md:col-span-3"><label className="label">메모</label><input className="input" value={f.note} onChange={set('note')} /></div>
      </div>
      <div className="card">
        <h2 className="mb-2 text-[14px] font-bold">품목</h2>
        <LineEditor lines={lines} setLines={setLines} currency={f.currency} customerId={f.customer_id} discount={false} />
        <div className="mt-3 flex"><Totals lines={lines.filter((l) => l.material)} currency={f.currency} taxRate={f.tax_rate === '' ? (acct?.is_foreign ? 0 : 10) : f.tax_rate} /></div>
      </div>
      {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={() => navigate(-1)}>취소</button>
        <button className="btn-primary" disabled={busy}>{busy ? '저장 중…' : '저장'}</button>
      </div>
    </form>
  )
}
