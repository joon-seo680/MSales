import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import { nowIso } from '../time'
import { Empty, Section, fmtDate, money, moneys } from './common'

// 휴면 거래처(수주 기준), 지난 판매 단가, 알림 종

// 휴면 거래처 표 (거래처 목록의 '휴면' 보기)
export function DormantList({ owner }) {
  const navigate = useNavigate()
  const [months, setMonths] = useState('')
  const [d, setD] = useState(null)
  useEffect(() => { api('/sales/dormant', { params: { owner_id: owner, months } }).then(setD).catch(() => setD({ rows: [] })) }, [owner, months])
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2 text-[12.5px]" style={{ borderColor: 'var(--border)', color: 'var(--text-muted)' }}>
        마지막 수주가
        <select className="input w-[90px] !py-1" value={months || String(d?.months ?? 6)} onChange={(e) => setMonths(e.target.value)}>
          {[3, 6, 9, 12, 18, 24].map((m) => <option key={m} value={m}>{m}개월</option>)}
        </select>
        넘은 거래처 {d ? `${d.rows.length}곳` : ''} · 그동안 판매가 큰 순서
      </div>
      <div className="overflow-x-auto">
        <table className="table">
          <thead><tr><th>거래처명</th><th>담당 영업</th><th>마지막 수주</th><th className="text-right">수주 횟수</th><th className="text-right">거래 없는 기간</th><th className="text-right">그동안 수주</th><th className="text-right">진행 중 영업기회</th></tr></thead>
          <tbody>
            {(d?.rows ?? []).map((r) => (
              <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/accounts/${r.id}`)}>
                <td className="font-semibold text-blue-700">{r.name}{r.is_foreign && <span className="ml-1 text-[11px] font-normal text-slate-400">해외</span>}</td>
                <td>{r.owner_name}</td>
                <td className="whitespace-nowrap">{fmtDate(r.last_date)}</td>
                <td className="text-right">{r.order_count}</td>
                <td className="text-right">{r.idle_days.toLocaleString()}일</td>
                <td className="text-right">{moneys(r.total)}</td>
                <td className={`text-right ${r.open_opportunities ? '' : 'text-slate-400'}`}>{r.open_opportunities ? `${r.open_opportunities}건` : '없음'}</td>
              </tr>
            ))}
            {d && !d.rows.length && <tr><td colSpan={7}><Empty>휴면 거래처가 없습니다.</Empty></td></tr>}
          </tbody>
        </table>
      </div>
    </>
  )
}

// 홈 카드: 휴면 거래처 5곳
export function DormantCard({ owner }) {
  const navigate = useNavigate()
  const [d, setD] = useState(null)
  useEffect(() => { api('/sales/dormant', { params: { owner_id: owner, limit: 5 } }).then(setD).catch(() => setD(null)) }, [owner])
  if (!d?.count) return null
  return (
    <Section type="account" title={`다시 연락할 거래처 (${d.months}개월 넘게 거래 없음)`} count={d.count}
      action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/accounts?view=dormant">전체 보기 →</Link>}>
      <table className="table">
        <tbody>
          {d.rows.map((r) => (
            <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/accounts/${r.id}`)}>
              <td className="max-w-[150px] truncate font-semibold">{r.name}</td>
              <td className="whitespace-nowrap text-[12px]" style={{ color: 'var(--text-muted)' }}>{fmtDate(r.last_date)}</td>
              <td className="whitespace-nowrap text-right text-[12px]">{moneys(r.total)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  )
}

// 견적·수주 품목: 이 거래처의 지난 판매 단가
export function useLastPrices(customerId, materialIds) {
  const [m, setM] = useState({})
  const key = `${customerId}|${materialIds.join(',')}`
  useEffect(() => {
    if (!customerId || !materialIds.length) { setM({}); return }
    api('/sales/last-prices', { params: { customer_id: customerId, material_ids: materialIds.join(',') } }).then(setM).catch(() => setM({}))
  }, [key])
  return m
}

export function LastPriceHint({ info, currency, onApply }) {
  const x = info?.latest
  if (!x) return null
  const same = x.currency === currency
  const where = `수주 ${x.no}`
  return (
    <div className="mt-0.5 whitespace-nowrap text-right text-[11px]" style={{ color: 'var(--text-muted)' }} title={`${fmtDate(x.date)} ${where} · 수량 ${x.quantity.toLocaleString()}`}>
      지난 {same && onApply
        ? <button type="button" className="font-semibold text-blue-700 hover:underline" onClick={() => onApply(String(x.unit_price))}>{money(x.unit_price, x.currency)}</button>
        : <b>{money(x.unit_price, x.currency)}</b>}
      {' '}({fmtDate(x.date).slice(2).replaceAll('-', '.')})
    </div>
  )
}

// ---------- 알림 종 (머리줄 오른쪽) ----------
const SEEN_KEY = 'sales-notif-seen'
const LEVEL = { danger: '#d92d20', warn: '#d97706', ok: '#1f8a5f', info: '#2f6fa8' }
const KIND_ICON = { task: 'check', opportunity: 'target', case: 'inbox', approval: 'doc', approval_result: 'doc', deal: 'columns', mention: 'users' }

export function NotificationBell() {
  const navigate = useNavigate()
  const [n, setN] = useState(null)
  const [open, setOpen] = useState(false)
  const [seen, setSeen] = useState(() => localStorage.getItem(SEEN_KEY) || '')
  const box = useRef(null)
  const load = () => api('/sales/notifications').then(setN).catch(() => {})
  useEffect(() => {
    load()
    const t = setInterval(load, 3 * 60 * 1000)
    return () => clearInterval(t)
  }, [])
  useEffect(() => {
    if (!open) return
    const close = (e) => { if (box.current && !box.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])
  const items = n?.items ?? []
  const fresh = items.filter((x) => !seen || x.at > seen).length
  const toggle = () => {
    if (!open) {
      load()
      const now = nowIso() // 서버 시각(UTC)과 같은 기준
      localStorage.setItem(SEEN_KEY, now)
      setTimeout(() => setSeen(now), 3000) // 열어 둔 동안은 새 알림 표시 유지
    }
    setOpen(!open)
  }
  return (
    <div className="relative" ref={box}>
      <button type="button" onClick={toggle} title="알림" className="relative rounded-md p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800">
        <Icon name="alert" className="h-[18px] w-[18px]" />
        {fresh > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-[17px] rounded-full bg-red-600 px-1 text-center text-[10.5px] font-bold leading-[17px] text-white">{fresh > 99 ? '99+' : fresh}</span>}
      </button>
      {open && (
        <div className="absolute right-0 top-9 z-50 w-[380px] max-w-[calc(100vw-16px)] overflow-hidden rounded-lg border shadow-xl" style={{ background: 'var(--surface)', borderColor: 'var(--border)' }}>
          <div className="flex items-center border-b px-3 py-2" style={{ borderColor: 'var(--border)' }}>
            <b className="text-[13.5px] text-slate-800">알림</b><span className="ml-1 text-[12px] text-slate-400">({items.length})</span>
            <button type="button" className="ml-auto text-[12px] text-blue-700 hover:underline" onClick={load}>새로고침</button>
          </div>
          <div className="max-h-[420px] overflow-y-auto">
            {items.length ? items.map((x) => (
              <button key={x.key} type="button" onClick={() => { setOpen(false); navigate(x.link) }}
                className="flex w-full gap-2.5 border-b px-3 py-2 text-left last:border-0 hover:bg-slate-50" style={{ borderColor: 'var(--border)' }}>
                <span className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full text-white" style={{ background: LEVEL[x.level] }}>
                  <Icon name={KIND_ICON[x.kind] ?? 'alert'} className="h-3 w-3" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-1 text-[13px] font-semibold text-slate-800">
                    <span className="truncate">{x.title}</span>
                    {(!seen || x.at > seen) && <span className="h-1.5 w-1.5 flex-none rounded-full bg-red-600" />}
                  </span>
                  <span className="block truncate text-[12px] text-slate-500">{x.detail}</span>
                </span>
              </button>
            )) : <Empty>챙길 알림이 없습니다.</Empty>}
          </div>
        </div>
      )}
    </div>
  )
}
