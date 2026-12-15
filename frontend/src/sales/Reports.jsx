import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, downloadFile } from '../api'
import { WeeklyReport } from './Team'
import { monthEnd, monthStart, quarterEnd, quarterStart, thisMonth, thisYear } from '../time'
import { Empty, ListHeader, OwnerSelect, Tabs, fmtDate, money, moneys, useMeta, useOwnerFilter } from './common'

// 분석 > 보고서: 영업기회·수주·활동을 기준별로 묶어 집계, 엑셀 내려받기 / 주간 보고
const KINDS = [['weekly', '주간 보고'], ['opportunities', '영업기회'], ['orders', '수주'], ['activities', '활동']]
const GROUPS = {
  opportunities: [['owner', '담당자'], ['stage', '단계'], ['month', '마감월'], ['account', '거래처'], ['source', '경로'], ['product', '제품']],
  weekly: [['owner', '담당자']],
  orders: [['month', '수주월'], ['account', '거래처'], ['owner', '담당자'], ['product', '제품']],
  activities: [['owner', '담당자'], ['kind', '종류'], ['month', '월']],
}
const STATUS = [['', '전체'], ['open', '진행 중'], ['won', '수주'], ['lost', '실주']]
const yearStart = () => `${thisYear()}-01-01`
const yearEnd = () => `${thisYear()}-12-31`

export function ReportsPage() {
  const meta = useMeta()
  const [kind, setKind] = useState(() => sessionStorage.getItem('sales-report-kind') ?? 'opportunities')
  const [group, setGroup] = useState(GROUPS[kind][0][0])
  const [owner, setOwner] = useOwnerFilter('reports')
  const [period, setPeriod] = useState({ date_from: yearStart(), date_to: yearEnd() })
  const [status, setStatus] = useState('')
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  const params = { group, owner_id: owner, status: kind === 'opportunities' ? status : '', ...period }
  useEffect(() => {
    setError('')
    if (kind === 'weekly') return
    api(`/sales/reports/${kind}`, { params }).then(setR).catch((e) => setError(e.message))
  }, [kind, group, owner, status, period.date_from, period.date_to])
  const pickKind = (k) => { sessionStorage.setItem('sales-report-kind', k); setR(null); setKind(k); setGroup(GROUPS[k][0][0]) }
  const xlsx = () => downloadFile(`/sales/reports/${kind}/excel`, params).catch((e) => alert(e.message))
  const quick = (from, to) => setPeriod({ date_from: from, date_to: to })
  const ym = thisMonth()
  return (
    <>
      <ListHeader type="forecast" title="보고서">
        {kind !== 'weekly' && <button className="btn-secondary" onClick={xlsx}>엑셀 내려받기</button>}
      </ListHeader>
      <div className="card p-0">
        <Tabs tabs={KINDS} value={kind} onChange={pickKind} />
        {kind === 'weekly' ? <WeeklyReport owner={owner} setOwner={setOwner} meta={meta} /> : <>
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
          <span className="text-[12.5px] text-slate-500">묶기</span>
          <div className="flex flex-wrap gap-1">
            {GROUPS[kind].map(([k, v]) => (
              <button key={k} type="button" onClick={() => setGroup(k)}
                className={`rounded-full px-3 py-1 text-[12.5px] ${group === k ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{v}</button>
            ))}
          </div>
          {kind === 'opportunities' && (
            <select className="input w-[100px]" value={status} onChange={(e) => setStatus(e.target.value)}>
              {STATUS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          )}
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
            <input className="input w-[140px]" type="date" value={period.date_from} onChange={(e) => setPeriod({ ...period, date_from: e.target.value })} />
            <span>~</span>
            <input className="input w-[140px]" type="date" value={period.date_to} onChange={(e) => setPeriod({ ...period, date_to: e.target.value })} />
            <button type="button" className="text-[12px] text-blue-700 hover:underline" onClick={() => quick(monthStart(ym), monthEnd(ym))}>이번 달</button>
            <button type="button" className="text-[12px] text-blue-700 hover:underline" onClick={() => quick(quarterStart(ym), quarterEnd(ym))}>이번 분기</button>
            <button type="button" className="text-[12px] text-blue-700 hover:underline" onClick={() => quick(yearStart(), yearEnd())}>올해</button>
          </div>
        </div>
        <div className="p-4">
          {error && <p className="text-sm text-red-600">{error}</p>}
          {!r ? <p className="text-slate-500">불러오는 중…</p>
            : kind === 'opportunities' ? <OppReport r={r} />
              : kind === 'orders' ? <OrderReport r={r} /> : <ActReport r={r} />}
        </div>
        </>}
      </div>
    </>
  )
}

// 가로 막대 (원화 기준, 원화가 없으면 건수)
function Bar({ value, max, color = 'bg-sky-400' }) {
  return (
    <div className="h-3 w-full rounded bg-slate-100">
      <div className={`h-3 rounded ${color}`} style={{ width: `${max ? Math.max(1, (value / max) * 100) : 0}%` }} />
    </div>
  )
}

function OppReport({ r }) {
  if (!r.groups.length) return <Empty>기간 안에 마감(예정)일이 있는 영업기회가 없습니다.</Empty>
  const max = Math.max(...r.groups.map((g) => g.amount.KRW ?? 0))
  const tot = r.groups.reduce((t, g) => ({ count: t.count + g.count, open: t.open + g.open, won: t.won + g.won, lost: t.lost + g.lost }), { count: 0, open: 0, won: 0, lost: 0 })
  const sum = (field) => r.groups.reduce((m, g) => { Object.entries(g[field]).forEach(([c, v]) => { m[c] = (m[c] ?? 0) + v }); return m }, {})
  return (
    <>
      <table className="table table-keep">
        <thead><tr><th>{r.group_label}</th><th className="w-[22%]" /><th className="text-right">건수</th><th className="text-right">진행</th><th className="text-right">수주</th><th className="text-right">실주</th>
          <th className="text-right">수주율</th><th className="text-right">금액</th><th className="text-right">수주 금액</th><th className="text-right">가중 금액</th></tr></thead>
        <tbody>
          {r.groups.map((g) => (
            <tr key={g.key}>
              <td className="font-semibold">{r.group === 'account' ? <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${g.key}`}>{g.label}</Link>
                : r.group === 'product' && g.key ? <Link className="text-blue-700 hover:underline" to={`/sales/products/${g.key}`}>{g.label}</Link> : g.label}
                {g.quantity != null && <span className="ml-1.5 text-[12px] font-normal text-slate-500">{g.quantity.toLocaleString()}개</span>}</td>
              <td><Bar value={g.amount.KRW ?? 0} max={max} /></td>
              <td className="text-right">{g.count}</td><td className="text-right">{g.open}</td><td className="text-right text-green-700">{g.won}</td><td className="text-right text-red-600">{g.lost}</td>
              <td className="text-right">{g.win_rate == null ? '-' : `${g.win_rate}%`}</td>
              <td className="text-right">{moneys(g.amount)}</td><td className="text-right">{moneys(g.won_amount)}</td><td className="text-right">{moneys(g.weighted)}</td>
            </tr>
          ))}
          <tr className="bg-slate-50 font-semibold">
            <td>합계</td><td />{r.group === 'product' ? <td colSpan={5} className="text-right text-[11.5px] font-normal text-slate-500">영업기회 하나가 여러 제품에 나뉘어 건수는 더하지 않음</td> : <>
            <td className="text-right">{tot.count}</td><td className="text-right">{tot.open}</td><td className="text-right">{tot.won}</td><td className="text-right">{tot.lost}</td>
            <td className="text-right">{tot.won + tot.lost ? `${Math.round((tot.won * 100) / (tot.won + tot.lost))}%` : '-'}</td></>}
            <td className="text-right">{moneys(sum('amount'))}</td><td className="text-right">{moneys(sum('won_amount'))}</td><td className="text-right">{moneys(sum('weighted'))}</td>
          </tr>
        </tbody>
      </table>
      <details className="mt-4">
        <summary className="cursor-pointer text-[13px] font-semibold">영업기회 목록 ({r.rows.length}건)</summary>
        <table className="table mt-2">
          <thead><tr><th>영업기회</th><th>거래처</th><th>단계</th><th className="text-right">금액</th><th className="text-right">확률</th><th>마감일</th><th>담당</th></tr></thead>
          <tbody>
            {r.rows.map((o) => (
              <tr key={o.id}>
                <td><Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${o.id}`}>{o.name}</Link></td>
                <td>{o.customer_name}</td><td>{o.stage_label}</td><td className="text-right">{money(o.amount, o.currency)}</td>
                <td className="text-right">{o.probability}%</td><td className="whitespace-nowrap">{fmtDate(o.close_date)}</td><td>{o.owner_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </>
  )
}

function OrderReport({ r }) {
  if (!r.groups.length) return <Empty>기간 안의 수주가 없습니다 (취소 제외).</Empty>
  const max = Math.max(...r.groups.map((g) => g.amount.KRW ?? 0))
  const prod = r.group === 'product'
  const total = r.groups.reduce((m, g) => { Object.entries(g.amount).forEach(([c, v]) => { m[c] = (m[c] ?? 0) + v }); return m }, {})
  return (
    <table className="table table-keep">
      <thead><tr><th>{r.group_label}</th><th className="w-[28%]" /><th className="text-right">수주 건수</th>{prod && <th className="text-right">수량</th>}<th className="text-right">공급가액</th></tr></thead>
      <tbody>
        {r.groups.map((g) => (
          <tr key={g.key}>
            <td className="font-semibold">{r.group === 'account' ? <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${g.key}`}>{g.label}</Link>
              : prod ? <Link className="text-blue-700 hover:underline" to={`/sales/products/${g.key}`}>{g.label}</Link> : g.label}</td>
            <td><Bar value={g.amount.KRW ?? 0} max={max} color="bg-green-500" /></td>
            <td className="text-right">{g.count}</td>
            {prod && <td className="text-right">{g.quantity.toLocaleString()} {g.unit}</td>}
            <td className="text-right">{moneys(g.amount)}</td>
          </tr>
        ))}
        <tr className="bg-slate-50 font-semibold"><td>합계</td><td /><td className="text-right">{prod ? '' : r.rows.length}</td>{prod && <td />}<td className="text-right">{moneys(total)}</td></tr>
      </tbody>
    </table>
  )
}

function ActReport({ r }) {
  if (!r.groups.length) return <Empty>기간 안의 활동이 없습니다.</Empty>
  const kinds = Object.entries(r.kinds)
  const max = Math.max(...r.groups.map((g) => g.count))
  return (
    <table className="table table-keep">
      <thead><tr><th>{r.group_label}</th><th className="w-[22%]" /><th className="text-right">전체</th>{kinds.map(([k, v]) => <th key={k} className="text-right">{v}</th>)}<th className="text-right">미완료 할 일</th></tr></thead>
      <tbody>
        {r.groups.map((g) => (
          <tr key={g.key}>
            <td className="font-semibold">{g.label}</td><td><Bar value={g.count} max={max} color="bg-violet-400" /></td>
            <td className="text-right font-semibold">{g.count}</td>
            {kinds.map(([k]) => <td key={k} className="text-right">{g[k] || ''}</td>)}
            <td className={`text-right ${g.open_tasks ? 'text-amber-700' : ''}`}>{g.open_tasks || ''}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
