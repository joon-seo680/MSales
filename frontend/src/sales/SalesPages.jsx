import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import { DormantCard } from './Insight'
import { todayLong } from '../time'
import { DealStrip } from './Deals'
import { Dashboard } from './Dashboard'
import { HomeReports } from './ReportBuilder'
import { Empty, KIND, OwnerSelect, Section, StageBadge, fmtDate, money, moneyList, moneys, useMeta, useOwnerFilter } from './common'

// M.SALES 홈: 실적 요약 · 파이프라인 · 진행 중 영업기회 · 할 일 · 최근 활동

function Kpi({ label, value, sub, tone }) {
  return (
    <div className="card px-4 py-3">
      <div className="text-[12px] font-medium" style={{ color: 'var(--text-muted)' }}>{label}</div>
      <div className="mt-1 text-[16px] font-bold leading-tight sm:text-[20px]" style={tone ? { color: tone } : undefined}>{value}</div>
      {sub && <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{sub}</div>}
    </div>
  )
}

// 통화가 여럿이면 첫 통화(원화)를 크게, 나머지는 아래 줄에 (잘리지 않게)
function MoneyKpi({ label, value, sub }) {
  const [first, ...rest] = moneyList(value)
  return (
    <Kpi label={label} value={first ? money(first[1], first[0]) : '-'}
      sub={<>{rest.map(([c, v]) => <span key={c} className="block" style={{ color: 'var(--text-muted)' }}>+ {money(v, c)}</span>)}{sub}</>} />
  )
}

// 이번 달 목표 달성 + (관리자) 할인 승인 대기
function GoalStrip({ owner, manage }) {
  const [f, setF] = useState(null)
  const [pending, setPending] = useState([])
  useEffect(() => {
    api('/sales/forecast', { params: { months: 1, owner_id: owner } }).then(setF).catch(() => {})
    if (manage) api('/sales/quotes', { params: { approval: 'pending' } }).then(setPending).catch(() => {})
  }, [owner, manage])
  const m = f?.months[0]
  if (!m || (!m.target && !pending.length)) return null
  const p = m.target ? Math.round((m.closed * 100) / m.target) : null
  const best = m.target ? Math.round(((m.closed + m.best_case) * 100) / m.target) : null
  return (
    <div className="mb-3 grid gap-3 lg:grid-cols-2">
      {m.target > 0 && (
        <Link to="/sales/forecast" className="card block px-4 py-3 hover:brightness-[0.98]">
          <div className="flex items-baseline gap-2">
            <span className="text-[12px] font-medium" style={{ color: 'var(--text-muted)' }}>이번 달 목표 달성</span>
            <span className="ml-auto text-[20px] font-bold" style={{ color: p >= 100 ? 'var(--ok)' : undefined }}>{p}%</span>
          </div>
          <div className="relative mt-1.5 h-3 overflow-hidden rounded" style={{ background: 'var(--surface-alt)' }}>
            <div className="absolute inset-y-0 left-0 bg-amber-300" style={{ width: `${Math.min(100, best)}%` }} />
            <div className="absolute inset-y-0 left-0" style={{ width: `${Math.min(100, p)}%`, background: 'var(--ok)' }} />
          </div>
          <div className="mt-1 text-[11.5px]" style={{ color: 'var(--text-faint)' }}>
            수주 {money(m.closed)} / 목표 {money(m.target)} · 유력 건까지 {best}%
          </div>
        </Link>
      )}
      {pending.length > 0 && (
        <Section title="할인 승인 대기" count={pending.length}>
          <table className="table">
            <tbody>
              {pending.slice(0, 5).map((q) => (
                <tr key={q.id}>
                  <td className="font-mono text-xs"><Link className="text-blue-700 hover:underline" to={`/sales/quotes/${q.id}`}>{q.quote_no}</Link></td>
                  <td>{q.customer_name}</td><td className="text-right">할인 {q.max_discount}%</td>
                  <td className="text-right">{money(q.subtotal, q.currency)}</td><td>{q.approval_requested_by_name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}
    </div>
  )
}

export function SalesHome() {
  const { user, can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [owner, setOwner] = useOwnerFilter('home')
  const [h, setH] = useState(null)
  const [error, setError] = useState('')
  const load = () => api('/sales/home', { params: { owner_id: owner } }).then(setH).catch((e) => setError(e.message))
  useEffect(() => { load() }, [owner])

  const done = async (a) => {
    try {
      await api(`/sales/activities/${a.id}/done`, { method: 'POST', body: { is_done: true } })
      load()
    } catch (e) {
      alert(e.message)
    }
  }
  const today = todayLong()
  const krw = (m) => m?.KRW ?? 0
  const pipeTotal = {}
  h?.pipeline.forEach((p) => Object.entries(p.amount).forEach(([c, v]) => { pipeTotal[c] = (pipeTotal[c] ?? 0) + v }))
  const maxKrw = Math.max(1, ...(h?.pipeline ?? []).map((p) => krw(p.amount)))

  return (
    <>
      <div className="card mb-3 flex flex-wrap items-center gap-3 px-5 py-4">
        <div>
          <div className="font-mono text-[12px]" style={{ color: 'var(--text-faint)' }}>{today}</div>
          <h1 className="text-[18px] font-bold">{user.name}님, 안녕하세요</h1>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">
          <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[165px]" />
        </div>
      </div>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}
      {h && (
        <>
          <div className="mb-3 grid grid-cols-2 gap-2 sm:gap-3 xl:grid-cols-5">
            <MoneyKpi label="이번 달 수주" value={h.won_month} />
            <MoneyKpi label="이번 분기 수주" value={h.won_quarter} />
            <Kpi label="분기 수주율" value={h.win_rate_quarter == null ? '-' : `${h.win_rate_quarter}%`} sub="수주 ÷ (수주+실주), 이번 분기 종료 건" />
            <MoneyKpi label="진행 중 파이프라인" value={pipeTotal} sub={`${h.pipeline.reduce((s, p) => s + p.count, 0)}건`} />
            <Kpi label="마감일 지난 기회" value={`${h.overdue_opportunities}건`} tone={h.overdue_opportunities ? 'var(--danger)' : undefined} sub="진행 중인데 마감 예정일이 지남" />
          </div>
          <DealStrip owner={owner} />
          <GoalStrip owner={owner} manage={can('sales.manage')} />
          <div className="grid grid-cols-[minmax(0,1fr)] gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
            <div className="space-y-3">
              <Section title="단계별 파이프라인">
                <div className="space-y-2.5 px-4 py-3">
                  {h.pipeline.map((p) => (
                    <div key={p.stage} className="flex items-center gap-3 text-[13px]">
                      <div className="w-[60px] flex-none font-semibold">{p.label}</div>
                      <div className="h-5 flex-1 overflow-hidden rounded" style={{ background: 'var(--surface-alt)' }}>
                        <div className="h-full rounded" style={{ width: `${(krw(p.amount) / maxKrw) * 100}%`, background: 'var(--info)', minWidth: p.count ? 4 : 0 }} />
                      </div>
                      <div className="w-auto max-w-[62%] flex-none text-right sm:w-[280px] sm:max-w-none sm:truncate" style={{ color: 'var(--text-muted)' }}>{p.count}건 · {moneys(p.amount)}</div>
                    </div>
                  ))}
                  <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>막대 길이는 원화 금액 기준</div>
                </div>
              </Section>
              <Section type="opportunity" title="진행 중인 기회" action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/opportunities">전체 보기 →</Link>}>
                {h.open_opportunities.length ? (
                  <table className="table">
                    <thead><tr><th>기회명</th><th>계정</th><th>단계</th><th className="text-right">금액</th><th>마감일</th></tr></thead>
                    <tbody>
                      {h.open_opportunities.map((o) => (
                        <tr key={o.id} className="cursor-pointer" onClick={() => navigate(`/sales/opportunities/${o.id}`)}>
                          <td className="font-semibold text-blue-700">{o.name}</td><td>{o.customer_name}</td><td><StageBadge o={o} /></td>
                          <td className="text-right">{money(o.amount, o.currency)}</td>
                          <td className={`whitespace-nowrap ${fmtDate(o.close_date) < fmtDate(h.today) ? 'font-semibold text-red-600' : ''}`}>{fmtDate(o.close_date)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty>진행 중인 기회가 없습니다.</Empty>}
              </Section>
            </div>
            <div className="space-y-3">
              <OpenCases owner={owner} />
              <DormantCard owner={owner} />
              <Section title="할 일 (지난 것 + 7일 안)" count={h.tasks.length}>
                {h.tasks.length ? h.tasks.map((a) => <ActLine key={a.id} a={a} onDone={can('sales.write') ? () => done(a) : null} />) : <Empty>할 일이 없습니다.</Empty>}
              </Section>
              <Section title="최근 활동">
                {h.recent_activities.length ? h.recent_activities.map((a) => <ActLine key={a.id} a={a} />) : <Empty>기록한 활동이 없습니다.</Empty>}
              </Section>
            </div>
          </div>
          <Dashboard owner={owner} />
          <HomeReports />
        </>
      )}
    </>
  )
}

// 열린 고객 문의 (중요도·기한 순 5건)
function OpenCases({ owner }) {
  const navigate = useNavigate()
  const [rows, setRows] = useState(null)
  useEffect(() => { api('/sales/cases', { params: { owner_id: owner } }).then(setRows).catch(() => setRows([])) }, [owner])
  if (!rows?.length) return null
  return (
    <Section type="case" title="처리할 VOC" count={rows.length} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/cases">전체 보기 →</Link>}>
      <table className="table">
        <tbody>
          {rows.slice(0, 5).map((r) => (
            <tr key={r.id} className="cursor-pointer" onClick={() => navigate(`/sales/cases/${r.id}`)}>
              <td className="max-w-[170px] truncate font-semibold">{r.priority === 'high' && <span className="mr-1 text-red-600">!</span>}{r.subject}</td>
              <td className="max-w-[90px] truncate">{r.customer_name}</td>
              <td className={`whitespace-nowrap text-[12px] ${r.overdue ? 'font-semibold text-red-600' : ''}`}>{r.due_date ? `${fmtDate(r.due_date)}${r.overdue ? ' 지남' : ''}` : r.status_label}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Section>
  )
}

function ActLine({ a, onDone }) {
  const k = KIND[a.kind] ?? KIND.note
  const to = a.case_id ? `/sales/cases/${a.case_id}` : a.opportunity_id ? `/sales/opportunities/${a.opportunity_id}` : a.contact_id ? `/sales/contacts/${a.contact_id}`
    : a.customer_id ? `/sales/accounts/${a.customer_id}` : `/sales/leads/${a.lead_id}`
  return (
    <div className="flex items-start gap-2.5 border-b px-4 py-2.5 last:border-0" style={{ borderColor: 'var(--border)' }}>
      {onDone ? <input type="checkbox" className="mt-1" onChange={onDone} title="완료로" /> : (
        <span className="mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full text-white" style={{ background: k.color }}>
          <Icon name={k.icon} className="h-3 w-3" />
        </span>
      )}
      <div className="min-w-0 flex-1">
        <Link to={to} className="block truncate text-[13px] font-semibold hover:underline">{a.subject}</Link>
        <div className="truncate text-[12px]" style={{ color: 'var(--text-muted)' }}>
          {a.kind_label} · {a.case_label ?? a.opportunity_name ?? a.contact_name ?? a.customer_name ?? a.lead_name}{a.owner_name ? ` · ${a.owner_name}` : ''}
        </div>
      </div>
      <span className={`whitespace-nowrap text-[12px] ${a.overdue ? 'font-semibold text-red-600' : ''}`} style={a.overdue ? undefined : { color: 'var(--text-faint)' }}>
        {fmtDate(a.activity_date)}
      </span>
    </div>
  )
}
