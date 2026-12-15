import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Badge, Empty, ListHeader, OwnerSelect, Pills, fmtDate, urlQ, useMeta, useOwnerFilter } from './common'

const SIZE = 50
export const actLink = (a) => (a.case_id ? `/sales/cases/${a.case_id}` : a.opportunity_id ? `/sales/opportunities/${a.opportunity_id}` : a.contact_id ? `/sales/contacts/${a.contact_id}`
  : a.customer_id ? `/sales/accounts/${a.customer_id}` : a.lead_id ? `/sales/leads/${a.lead_id}` : null)

// 활동 전체 목록. 만 건이 넘으므로 서버에서 50건씩 나눠 받는다
export function ActivityList() {
  const { can } = useAuth()
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('activities')
  const [f, setF] = useState({ status: '', kind: '', date_from: '', date_to: '' })
  const [q, setQ] = useState(urlQ)
  const [find, setFind] = useState(q)
  const [offset, setOffset] = useState(0)
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  const load = () => api('/sales/activities-page', { params: { q: find, owner_id: owner, ...f, offset, limit: SIZE } }).then((x) => { setR(x); setError('') }).catch((e) => setError(e.message))
  useEffect(() => { load() }, [find, owner, f, offset])
  const set = (p) => { setOffset(0); setF({ ...f, ...p }) }
  const toggle = async (a) => {
    try {
      await api(`/sales/activities/${a.id}/done`, { method: 'POST', body: { is_done: !a.is_done } })
      load()
    } catch (e) {
      setError(e.message)
    }
  }
  const total = r?.total ?? 0
  return (
    <>
      <ListHeader type="activity" title="활동" />
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); setOffset(0); setFind(q) }}>
          <Pills tabs={[['', '전체'], ['open', '남은 할 일'], ['overdue', '기한 지난 할 일']]} value={f.status} onChange={(k) => set({ status: k, kind: '' })} />
          <span className="text-[12.5px] text-slate-500">{total.toLocaleString()}건</span>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {!f.status && <select className="input w-[110px]" aria-label="종류" value={f.kind} onChange={(e) => set({ kind: e.target.value })}>
              <option value="">모든 종류</option>{Object.entries(meta?.activity_kinds ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>}
            <input className="input w-[140px]" type="date" aria-label="시작일" value={f.date_from} onChange={(e) => set({ date_from: e.target.value })} />~
            <input className="input w-[140px]" type="date" aria-label="끝일" value={f.date_to} onChange={(e) => set({ date_to: e.target.value })} />
            <OwnerSelect value={owner} onChange={(v) => { setOffset(0); setOwner(v) }} meta={meta} className="input w-[130px]" />
            <input className="input w-[200px]" placeholder="제목·내용·거래처 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>날짜</th><th>종류</th><th>제목</th><th>거래처·리드</th><th>관련</th><th>담당</th></tr></thead>
            <tbody>
              {(r?.rows ?? []).map((a) => {
                const to = actLink(a)
                return (
                  <tr key={a.id}>
                    <td className={`whitespace-nowrap ${a.overdue ? 'font-semibold text-red-600' : ''}`}>{fmtDate(a.activity_date)}{a.overdue ? ' 지남' : ''}</td>
                    <td className="whitespace-nowrap"><Badge cls="bg-slate-100 text-slate-700">{a.kind_label}</Badge></td>
                    <td className="max-w-[420px]">
                      <span className="flex items-start gap-2">
                        {a.kind === 'task' && <input type="checkbox" className="mt-0.5 flex-none" aria-label="완료" checked={a.is_done} disabled={!can('sales.write')} onChange={() => toggle(a)} />}
                        <span className="min-w-0">{to ? <Link className={`font-semibold text-blue-700 hover:underline ${a.is_done && a.kind === 'task' ? 'line-through opacity-60' : ''}`} to={to}>{a.subject}</Link> : a.subject}
                          {a.body && <span className="block truncate text-[12px] text-slate-500" title={a.body}>{a.body}</span>}</span>
                      </span>
                    </td>
                    <td>{a.customer_name ?? a.lead_name}</td>
                    <td>{a.case_label ?? a.opportunity_name ?? a.contact_name}</td>
                    <td className="whitespace-nowrap">{a.owner_name}</td>
                  </tr>
                )
              })}
              {r && !r.rows.length && <tr><td colSpan={6}><Empty>활동이 없습니다. 활동은 거래처·연락처·영업기회·리드·문의 화면의 '활동' 칸에서 기록합니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        {total > SIZE && (
          <div className="flex items-center justify-end gap-2 border-t px-4 py-2 text-[12.5px]" style={{ borderColor: 'var(--border)' }}>
            <span className="mr-2 text-slate-500">{(offset + 1).toLocaleString()}–{Math.min(total, offset + SIZE).toLocaleString()} / {total.toLocaleString()}</span>
            <button type="button" className="btn-secondary !py-1" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - SIZE))}>이전</button>
            <button type="button" className="btn-secondary !py-1" disabled={offset + SIZE >= total} onClick={() => setOffset(offset + SIZE)}>다음</button>
          </div>
        )}
      </div>
    </>
  )
}
