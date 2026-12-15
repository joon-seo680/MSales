import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, fmtQty, MATERIAL_TYPES } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { FileSection } from './Files'
import { Empty, ListHeader, RecordHeader, Section, fmtDate, money, todayStr, urlQ, useAccountOptions, useMeta } from './common'

// 제품 = M.MFG 자재 (용역 제외). 영업은 판매 단가(가격표)만 관리
const TYPES = Object.entries(MATERIAL_TYPES).filter(([k]) => k !== 'SV')
export const matLabel = (m) => `${m.code ? `${m.code} ` : ''}${m.name}${m.spec ? ` / ${m.spec}` : ''}`

const priceText = (ps) => (ps?.length ? ps.map((p) => money(p.unit_price, p.currency)).join(' · ') : '')

export function ProductList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const [creating, setCreating] = useState(false)
  const [q, setQ] = useState(urlQ)
  const [type, setType] = useState(() => (urlQ() ? '' : 'FG'))
  const [priced, setPriced] = useState(false)
  const [rows, setRows] = useState([])
  const [error, setError] = useState('')
  const pg = usePaged(rows, 20, 'sales-products')
  const load = () => api('/sales/products', { params: { q, material_type: type, priced } }).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [type, priced])
  return (
    <>
      <ListHeader type="product" title="제품·가격표">
        {can('material.write') && <button className="btn-primary" onClick={() => setCreating(true)}>제품 등록</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <span className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{rows.length}건{rows.length >= 300 ? ' (300건까지, 검색으로 좁히세요)' : ''}</span>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1 text-[12.5px]"><input type="checkbox" checked={priced} onChange={(e) => setPriced(e.target.checked)} />단가 있는 것만</label>
            <select className="input w-[110px]" value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">모든 유형</option>
              {TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <input className="input w-[240px]" placeholder="품번·품명·규격 검색 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>품번</th><th>품명</th><th>규격</th><th>유형</th><th>단위</th><th className="text-right">표준 단가</th></tr></thead>
            <tbody>
              {pg.rows.map((m) => (
                <tr key={m.id} className="cursor-pointer" onClick={() => navigate(`/sales/products/${m.id}`)}>
                  <td className="font-mono text-xs">{m.code ?? '-'}</td>
                  <td className="font-semibold text-blue-700">{m.name}</td>
                  <td>{m.spec}</td>
                  <td>{MATERIAL_TYPES[m.material_type]}</td>
                  <td>{m.unit}</td>
                  <td className="text-right">{priceText(m.prices)}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={6}><Empty>제품이 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
      {creating && <MaterialForm onClose={() => setCreating(false)} onSaved={(m) => navigate(`/sales/products/${m.id}`)} />}
    </>
  )
}

export function ProductDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const [m, setM] = useState(null)
  const [adding, setAdding] = useState(false)
  const [error, setError] = useState('')
  const load = () => api(`/sales/products/${id}`).then(setM).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!m) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const std = m.prices.filter((p) => !p.customer_id)
  const cust = m.prices.filter((p) => p.customer_id)
  const del = async (p) => {
    if (!window.confirm(`${money(p.unit_price, p.currency)} (${fmtDate(p.valid_from)}부터) 단가를 지울까요?`)) return
    try {
      await api(`/sales/prices/${p.id}`, { method: 'DELETE' })
      load()
    } catch (e) {
      alert(e.message)
    }
  }
  const table = (rows, withCustomer) => (
    <table className="table">
      <thead><tr>{withCustomer && <th>거래처</th>}<th>통화</th><th className="text-right">단가</th><th>적용일</th><th>메모</th><th>상태</th><th /></tr></thead>
      <tbody>
        {rows.map((p) => (
          <tr key={p.id} className={p.current ? '' : 'text-slate-400'}>
            {withCustomer && <td>{p.customer_name}</td>}
            <td>{p.currency}</td>
            <td className="text-right font-semibold">{money(p.unit_price, p.currency)}</td>
            <td className="whitespace-nowrap">{fmtDate(p.valid_from)}</td>
            <td>{p.note}</td>
            <td>{p.current ? <span className="rounded bg-green-100 px-1.5 py-0.5 text-xs text-green-800">적용 중</span> : fmtDate(p.valid_from) > todayStr() ? '예정' : '지난 단가'}</td>
            <td className="text-right">{can('sales.write') && <button type="button" className="text-xs text-red-600 hover:underline" onClick={() => del(p)}>삭제</button>}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/products">제품·가격표</Link> ›</div>
      <RecordHeader type="product" title={m.name} sub={MATERIAL_TYPES[m.material_type]}
        fields={[{ label: '품번', value: m.code }, { label: '규격', value: m.spec }, { label: '단위', value: m.unit }]}>
        {can('sales.write') && <button className="btn-primary" onClick={() => setAdding(true)}>단가 등록</button>}
      </RecordHeader>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-3">
          <Section title="표준 단가" count={std.length}>{std.length ? table(std) : <Empty>표준 단가가 없습니다. [단가 등록]으로 넣으세요.</Empty>}</Section>
          <Section title="거래처 특별 단가" count={cust.length}>{cust.length ? table(cust, true) : <Empty>거래처 특별 단가가 없습니다.</Empty>}</Section>
          <p className="px-1 text-[12px]" style={{ color: 'var(--text-faint)' }}>같은 통화에서 적용일이 오늘 이전 중 가장 늦은 단가가 '적용 중'입니다. 견적에는 거래처 특별 단가 → 표준 단가 → 그 거래처 최근 판매가 순으로 채웁니다.</p>
        </div>
        <div className="space-y-3">
        <Section title="최근 판매 (수주)" count={m.recent_sales.length}>
          {m.recent_sales.length ? (
            <table className="table">
              <thead><tr><th>수주일</th><th>거래처</th><th className="text-right">수량</th><th className="text-right">단가</th></tr></thead>
              <tbody>
                {m.recent_sales.map((r) => (
                  <tr key={`${r.order_no}-${r.quantity}-${r.unit_price}`}><td className="whitespace-nowrap"><Link className="text-blue-700 hover:underline" to={`/sales/orders/${r.order_id}`}>{fmtDate(r.order_date)}</Link></td><td>{r.customer}</td><td className="text-right">{fmtQty(r.quantity)}</td><td className="text-right">{money(r.unit_price, r.currency)}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <Empty>판매 이력이 없습니다.</Empty>}
        </Section>
        <FileSection type="product" id={m.id} />
        </div>
      </div>
      {adding && <PriceForm material={m} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); load() }} />}
    </>
  )
}

// 시험용 제품 등록 (main 에서는 M.MFG 자재코드 화면이 맡는다 — 합칠 때 이 창은 뺀다)
function MaterialForm({ onClose, onSaved }) {
  const [f, setF] = useState({ material_type: 'FG', name: '', spec: '', unit: 'EA' })
  const [error, setError] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    try {
      onSaved(await api('/materials', { method: 'POST', body: f }))
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title="제품 등록" onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div><label className="label">유형</label><select className="input" value={f.material_type} onChange={set('material_type')}>{TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
        <div><label className="label">단위 *</label><input className="input" value={f.unit} onChange={set('unit')} /></div>
        <div className="col-span-2"><label className="label">품명 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus /></div>
        <div className="col-span-2"><label className="label">규격</label><input className="input" value={f.spec} onChange={set('spec')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={!f.name.trim() || !f.unit.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

function PriceForm({ material, onClose, onSaved }) {
  const meta = useMeta()
  const accounts = useAccountOptions()
  const [f, setF] = useState({ customer_id: '', currency: 'KRW', unit_price: '', valid_from: todayStr(), note: '' })
  const [error, setError] = useState('')
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    try {
      await api('/sales/prices', { method: 'POST', body: { ...f, material_id: material.id, customer_id: f.customer_id ? Number(f.customer_id) : null, unit_price: Number(f.unit_price) } })
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`단가 등록 — ${material.name}`} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label">거래처 (비우면 표준 단가)</label>
          <select className="input" value={f.customer_id} onChange={set('customer_id')}>
            <option value="">표준 단가 (모든 거래처)</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div><label className="label">통화</label>
          <select className="input" value={f.currency} onChange={set('currency')}>{(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        <div><label className="label">단가 *</label><input className="input text-right" type="number" step="any" min="0" value={f.unit_price} onChange={set('unit_price')} autoFocus /></div>
        <div><label className="label">적용일 *</label><input className="input" type="date" value={f.valid_from} onChange={set('valid_from')} /></div>
        <div><label className="label">메모</label><input className="input" value={f.note} onChange={set('note')} placeholder="예: 2027년 단가 인상" /></div>
        <p className="col-span-2 text-[12px]" style={{ color: 'var(--text-faint)' }}>단가를 바꿀 때는 지우지 말고 새 적용일로 등록하세요. 지난 단가는 이력으로 남습니다.</p>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={f.unit_price === '' || !f.valid_from}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

// 제품 고르기 창 (견적·수주 품목 추가)
export function ProductPicker({ onPick, onClose }) {
  const [q, setQ] = useState('')
  const [type, setType] = useState('FG')
  const [rows, setRows] = useState(null)
  const load = () => api('/sales/products', { params: { q, material_type: type, limit: 100 } }).then(setRows).catch(() => setRows([]))
  useEffect(() => { load() }, [type])
  return (
    <Modal title="제품 고르기" onClose={onClose} wide>
      <form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); load() }}>
        <select className="input w-[110px]" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">모든 유형</option>
          {TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <input className="input flex-1" placeholder="품번·품명·규격 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} autoFocus />
        <button className="btn-secondary"><Icon name="search" className="h-4 w-4" /></button>
      </form>
      <div className="max-h-[55vh] overflow-y-auto">
        <table className="table">
          <thead><tr><th>품번</th><th>품명</th><th>규격</th><th>단위</th><th className="text-right">표준 단가</th></tr></thead>
          <tbody>
            {(rows ?? []).map((m) => (
              <tr key={m.id} className="cursor-pointer" onClick={() => onPick(m)}>
                <td className="font-mono text-xs">{m.code ?? '-'}</td><td className="font-semibold text-blue-700">{m.name}</td><td>{m.spec}</td><td>{m.unit}</td>
                <td className="text-right">{priceText(m.prices)}</td>
              </tr>
            ))}
            {rows && !rows.length && <tr><td colSpan={5}><Empty>찾는 제품이 없습니다.</Empty></td></tr>}
          </tbody>
        </table>
      </div>
    </Modal>
  )
}
