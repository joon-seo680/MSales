import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { monthEnd, monthStart, quarterEnd, quarterStart, shiftMonth, thisMonth, thisYear } from '../time'
import { Empty, Pills, Section, fmtDate, moneys } from './common'

const ranges = () => {
  const m = thisMonth()
  return { month: [monthStart(m), monthEnd(m)], last: [monthStart(shiftMonth(m, -1)), monthEnd(shiftMonth(m, -1))], quarter: [quarterStart(m), quarterEnd(m)], year: [`${thisYear()}-01-01`, `${thisYear()}-12-31`] }
}

// 홈 아래쪽: 기간을 골라 보는 숫자 (리드·견적·수주·담당자 순위·문의·프로젝트)
export function Dashboard({ owner }) {
  const [key, setKey] = useState('month')
  const [d, setD] = useState(null)
  useEffect(() => {
    const [a, b] = ranges()[key]
    api('/sales/dashboard', { params: { date_from: a, date_to: b, owner_id: owner } }).then(setD).catch(() => setD(null))
  }, [key, owner])
  if (!d) return null
  const stats = [['새 리드', `${d.leads_new}건`], ['리드 전환', `${d.leads_converted}건`], ['만든 견적', `${d.quotes}건`], ['수주 등록', `${d.orders}건`],
    ['수주한 영업기회', `${d.won_count}건`, moneys(d.won_amount)], ['수주율', d.win_rate == null ? '-' : `${d.win_rate}%`, `수주 ${d.won_count} · 실주 ${d.lost_count}`]]
  return (
    <div className="mt-3">
      <div className="card p-0">
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
          <h3 className="mr-2 text-[14px] font-bold">기간별 숫자</h3>
          <Pills tabs={[['month', '이번 달'], ['last', '지난달'], ['quarter', '이번 분기'], ['year', '올해']]} value={key} onChange={setKey} />
          <span className="ml-auto text-[12px]" style={{ color: 'var(--text-faint)' }}>{fmtDate(d.date_from)} ~ {fmtDate(d.date_to)}</span>
        </div>
        <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-4 py-3 sm:grid-cols-3 xl:grid-cols-6">
          {stats.map(([l, v, s]) => <div key={l}><div className="text-[12px]" style={{ color: 'var(--text-muted)' }}>{l}</div><div className="text-[18px] font-bold">{v}</div>{s && <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{s}</div>}</div>)}
        </div>
      </div>
      <div className="mt-3 grid items-start gap-3 lg:grid-cols-3">
        <Section title="담당자별 수주 (전체)" count={d.top_owners.length}>
          {d.top_owners.length ? <table className="table"><tbody>{d.top_owners.map((t) => <tr key={t.owner_id ?? 0}><td>{t.owner_name}</td><td className="text-right">{t.count}건</td><td className="text-right">{moneys(t.amount)}</td></tr>)}</tbody></table> : <Empty>이 기간에 수주한 영업기회가 없습니다.</Empty>}
        </Section>
        <Section type="case" title="열린 고객 문의" count={d.cases.reduce((s, c) => s + c.count, 0)} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/cases">보기 →</Link>}>
          <table className="table"><tbody>{d.cases.map((c) => <tr key={c.status}><td>{c.label}</td><td className="text-right">{c.count}건</td></tr>)}</tbody></table>
        </Section>
        <Section type="project" title="지연된 프로젝트" count={d.projects_delayed} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/projects">전체 {d.projects_open}건 →</Link>}>
          {d.delayed_projects.length ? <table className="table"><tbody>{d.delayed_projects.map((p) => <tr key={p.id}><td><Link className="text-blue-700 hover:underline" to={`/sales/projects/${p.id}`}>{p.name}</Link></td><td className="text-right">{p.progress}%</td><td className="whitespace-nowrap text-right font-semibold text-red-600">{p.days}일 지남</td></tr>)}</tbody></table> : <Empty>지연된 프로젝트가 없습니다.</Empty>}
        </Section>
      </div>
    </div>
  )
}
