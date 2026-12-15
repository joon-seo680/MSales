import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, downloadFile } from '../api'
import { Empty, ListHeader, OwnerSelect, fmtDate, money, moneys } from './common'
import { mondayOf, shiftDays as shift, todayStr } from '../time'


// 보고서 > 주간 보고: 한 주(월~일) 동안 담당자별로 무엇을 했는지
export function WeeklyReport({ owner, setOwner, meta }) {
  const [week, setWeek] = useState(() => mondayOf(todayStr()))
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    setError('')
    api('/sales/reports-weekly', { params: { week_start: week, owner_id: owner } }).then(setR).catch((e) => setError(e.message))
  }, [week, owner])
  const xlsx = () => downloadFile('/sales/reports-weekly/excel', { week_start: week, owner_id: owner }).catch((e) => alert(e.message))
  const thisWeek = mondayOf(todayStr())
  const kinds = r ? Object.entries(r.kinds) : []
  const who = (x) => (owner ? null : <span className="text-slate-500">{x.owner_name ? ` · ${x.owner_name}` : ''}</span>)
  return (
    <>
      <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
        <button type="button" className="btn-secondary" onClick={() => setWeek(shift(week, -7))}>‹ 지난주</button>
        <input className="input w-[150px]" type="date" value={week} onChange={(e) => e.target.value && setWeek(mondayOf(e.target.value))} />
        <span className="text-[13px] font-semibold">{week} (월) ~ {shift(week, 6)} (일)</span>
        <button type="button" className="btn-secondary" onClick={() => setWeek(shift(week, 7))} disabled={week >= thisWeek}>다음 주 ›</button>
        {week !== thisWeek && <button type="button" className="text-[12px] text-blue-700 hover:underline" onClick={() => setWeek(thisWeek)}>이번 주</button>}
        <div className="ml-auto flex items-center gap-2">
          <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
          <button className="btn-secondary" onClick={xlsx}>엑셀 내려받기</button>
        </div>
      </div>
      <div className="space-y-5 p-4">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {!r ? <p className="text-slate-500">불러오는 중…</p> : (
          <>
            <div className="overflow-x-auto">
              <table className="table table-keep">
                <thead>
                  <tr><th>담당</th><th className="text-right">활동</th>{kinds.map(([k, v]) => <th key={k} className="text-right text-slate-500">{v}</th>)}
                    <th className="text-right">새 영업기회</th><th className="text-right">단계 변경</th><th className="text-right">수주</th><th className="text-right">실주</th>
                    <th className="text-right">수주 금액</th><th className="text-right">견적</th><th className="text-right">주문</th><th className="text-right">문의 접수·종료</th>
                    <th className="text-right">다음 주 할 일</th></tr>
                </thead>
                <tbody>
                  {r.owners.map((o) => (
                    <tr key={o.owner_id ?? 0}>
                      <td className="font-semibold">{o.owner_name}</td>
                      <td className="text-right font-semibold">{o.activity_total || ''}</td>
                      {kinds.map(([k]) => <td key={k} className="text-right text-slate-500">{o.activities[k] || ''}</td>)}
                      <td className="text-right">{o.new_opps || ''}</td><td className="text-right">{o.stage_changes || ''}</td>
                      <td className="text-right text-green-700">{o.won || ''}</td><td className="text-right text-red-600">{o.lost || ''}</td>
                      <td className="text-right">{moneys(o.won_amount)}</td><td className="text-right">{o.quotes || ''}</td>
                      <td className="text-right">{o.orders ? <>{o.orders} <span className="text-slate-500">({moneys(o.order_amount)})</span></> : ''}</td>
                      <td className="text-right">{o.cases_new || o.cases_closed ? `${o.cases_new} · ${o.cases_closed}` : ''}</td>
                      <td className="text-right">{o.next_tasks || ''}{o.overdue_tasks ? <span className="text-red-600"> (지남 {o.overdue_tasks})</span> : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <Block title="수주·실주" rows={r.closed} empty="이번 주에 끝난 영업기회가 없습니다.">
                {(x) => <><Badge won={x.stage === 'won'} /> <OppLink x={x} />{who(x)}<span className="float-right">{money(x.amount, x.currency)}</span>
                  {x.lost_reason && <div className="text-[12px] text-red-700">사유: {x.lost_reason}</div>}</>}
              </Block>
              <Block title="새 영업기회" rows={r.new_opportunities} empty="이번 주에 새로 만든 영업기회가 없습니다.">
                {(x) => <><OppLink x={x} />{who(x)} <span className="text-slate-500">· {x.stage_label}</span><span className="float-right">{money(x.amount, x.currency)}</span></>}
              </Block>
              <Block title="단계 변경" rows={r.stage_changes} empty="진행 단계가 바뀐 영업기회가 없습니다.">
                {(x) => <><OppLink x={x} />{who(x)} <span className="text-slate-500">· {x.from_stage} → </span><b>{x.to_stage}</b><span className="float-right text-slate-500">{fmtDate(x.changed_at)}</span></>}
              </Block>
              <Block title={`다음 주까지 할 일 (~${fmtDate(r.next_week_end)})`} rows={r.tasks} empty="남은 할 일이 없습니다.">
                {(x) => <><span className={x.overdue ? 'font-semibold text-red-600' : 'text-slate-500'}>{fmtDate(x.date)}</span> {x.subject}{who(x)}</>}
              </Block>
              <Block title="견적" rows={r.quotes} empty="이번 주 견적이 없습니다.">
                {(x) => <><Link className="text-blue-700 hover:underline" to={`/sales/quotes/${x.id}`}>{x.quote_no}</Link> {x.customer_name}{who(x)}<span className="float-right">{money(x.amount, x.currency)}</span></>}
              </Block>
              <Block title="수주(주문)" rows={r.orders} empty="이번 주 수주가 없습니다.">
                {(x) => <><Link className="text-blue-700 hover:underline" to={`/sales/orders/${x.id}`}>{x.order_no}</Link> {x.customer_name}{who(x)}<span className="float-right">{money(x.amount, x.currency)}</span></>}
              </Block>
            </div>
          </>
        )}
      </div>
    </>
  )
}

const Badge = ({ won }) => <span className={`rounded px-1.5 py-0.5 text-[11.5px] font-medium ${won ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-700'}`}>{won ? '수주' : '실주'}</span>
const OppLink = ({ x }) => <><Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${x.id}`}>{x.name}</Link> <span className="text-slate-500">{x.customer_name}</span></>

function Block({ title, rows, empty, children }) {
  return (
    <div>
      <h3 className="mb-1.5 text-[13.5px] font-bold">{title} <span className="font-normal text-slate-500">{rows.length}</span></h3>
      {rows.length ? (
        <ul className="divide-y rounded border text-[13px]" style={{ borderColor: 'var(--border)' }}>
          {rows.map((x) => <li key={`${x.id}-${x.changed_at ?? ''}`} className="px-3 py-1.5">{children(x)}</li>)}
        </ul>
      ) : <Empty>{empty}</Empty>}
    </div>
  )
}

// 도구 > 담당자 변경 (관리자): 퇴사·담당 이동 때 한 사람이 맡은 것을 한 번에 다른 사람에게
export function OwnerTransferPage() {
  const [owners, setOwners] = useState([])
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [pv, setPv] = useState(null)
  const [kinds, setKinds] = useState([])
  const [closed, setClosed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [error, setError] = useState('')
  const loadOwners = () => api('/sales/owner-transfer/owners').then(setOwners).catch((e) => setError(e.message))
  useEffect(() => { loadOwners() }, [])
  const loadPv = (id) => api('/sales/owner-transfer/preview', { params: { from_owner_id: id } }).then((p) => {
    setPv(p)
    setKinds(Object.keys(p).filter((k) => p[k].open > 0))
  }).catch((e) => setError(e.message))
  useEffect(() => {
    setPv(null)
    setMsg('')
    if (from) loadPv(from)
  }, [from])
  const n = (k) => (pv ? (closed ? pv[k].all : pv[k].open) : 0)
  const total = kinds.reduce((t, k) => t + n(k), 0)
  const src = owners.find((o) => String(o.id) === from)
  const dst = owners.find((o) => String(o.id) === to)
  const run = async () => {
    if (!window.confirm(`${src.name} 님이 맡은 ${total}건의 담당을 ${dst.name} 님으로 바꿀까요?`)) return
    setBusy(true)
    setError('')
    try {
      const r = await api('/sales/owner-transfer', { method: 'POST', body: { from_owner_id: Number(from), to_owner_id: Number(to), kinds, include_closed: closed } })
      setMsg(`${r.total}건의 담당을 ${dst.name} 님으로 바꿨습니다.`)
      loadPv(from)
      loadOwners()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <ListHeader type="import" title="담당자 일괄 변경" />
      <div className="card max-w-[720px] space-y-4">
        <p className="text-[13px] text-slate-600">퇴사·담당 이동 때 한 사람이 맡은 거래처·영업기회·할 일 등을 한 번에 다른 사람에게 넘깁니다. 바꾼 내용은 각 항목의 변경이력에 남습니다.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <div><label className="label">지금 담당</label>
            <select className="input" value={from} onChange={(e) => setFrom(e.target.value)}>
              <option value="">사람 선택</option>
              {owners.filter((o) => o.has_items).map((o) => <option key={o.id} value={o.id}>{o.name}{o.is_active ? '' : ' (사용중지)'}</option>)}
            </select>
          </div>
          <div><label className="label">넘겨받을 사람</label>
            <select className="input" value={to} onChange={(e) => setTo(e.target.value)}>
              <option value="">사람 선택</option>
              {owners.filter((o) => o.can_receive && String(o.id) !== from).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </div>
        </div>
        {pv && (
          <>
            <div>
              <div className="mb-1.5 flex items-center gap-3">
                <span className="label mb-0">넘길 것</span>
                <label className="flex items-center gap-1.5 text-[12.5px]"><input type="checkbox" checked={closed} onChange={(e) => setClosed(e.target.checked)} />끝난 것도 (종료 영업기회·전환 리드·종료 문의·끝난 할 일·완료 수주)</label>
              </div>
              <div className="grid gap-1.5 sm:grid-cols-2">
                {Object.entries(pv).map(([k, v]) => (
                  <label key={k} className={`flex items-center gap-2 rounded border px-3 py-1.5 text-[13px] ${n(k) ? '' : 'text-slate-400'}`} style={{ borderColor: 'var(--border)' }}>
                    <input type="checkbox" disabled={!n(k)} checked={kinds.includes(k) && n(k) > 0}
                      onChange={(e) => setKinds(e.target.checked ? [...kinds, k] : kinds.filter((x) => x !== k))} />
                    {v.label}<span className="ml-auto font-semibold">{n(k)}건</span>
                    {!closed && v.all > v.open && <span className="text-[11.5px] text-slate-400">(끝난 것 {v.all - v.open})</span>}
                  </label>
                ))}
              </div>
            </div>
            <div className="flex items-center gap-3">
              {error && <span className="text-sm text-red-600">{error}</span>}
              {msg && <span className="text-sm text-green-700">{msg}</span>}
              <button className="btn-primary ml-auto" disabled={busy || !to || !total} onClick={run}>{total}건 담당 바꾸기</button>
            </div>
          </>
        )}
        {!pv && error && <p className="text-sm text-red-600">{error}</p>}
      </div>
    </>
  )
}
