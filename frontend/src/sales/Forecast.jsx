import { useEffect, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import { Empty, ListHeader, OwnerSelect, Tabs, money, useMeta, useOwnerFilter } from './common'
import { thisMonth, thisYear } from '../time'

// 분석 > 목표·예측: 월별 목표 대비 실적(수주), 마감 예정 월별 매출 예측
const pct = (a, b) => (b ? Math.round((a * 100) / b) : null)
const short = (v, cur) => {
  if (cur !== 'KRW') return money(v, cur)
  if (Math.abs(v) >= 1e8) return `${(v / 1e8).toFixed(1).replace(/\.0$/, '')}억`
  if (Math.abs(v) >= 1e4) return `${Math.round(v / 1e4).toLocaleString()}만`
  return `${Math.round(v).toLocaleString()}원`
}

export function ForecastPage() {
  const [tab, setTab] = useState(() => sessionStorage.getItem('sales-forecast-tab') ?? 'forecast')
  const pick = (t) => { sessionStorage.setItem('sales-forecast-tab', t); setTab(t) }
  return (
    <>
      <ListHeader type="forecast" title="예측" />
      <div className="card p-0">
        <Tabs tabs={[['forecast', '매출 예측'], ['targets', '목표 대비 실적']]} value={tab} onChange={pick} />
        <div className="p-4">{tab === 'forecast' ? <Forecast /> : <Targets />}</div>
      </div>
    </>
  )
}

function CurrencySelect({ value, onChange, meta }) {
  return (
    <select className="input w-[105px]" value={value} onChange={(e) => onChange(e.target.value)}>
      {(meta?.currencies ?? ['KRW']).map((c) => <option key={c}>{c}</option>)}
    </select>
  )
}

function Forecast() {
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('forecast')
  const [cur, setCur] = useState('KRW')
  const [months, setMonths] = useState(3)
  const [f, setF] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api('/sales/forecast', { params: { owner_id: owner, currency: cur, months } }).then(setF).catch((e) => setError(e.message))
  }, [owner, cur, months])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!f) return <p className="text-slate-500">불러오는 중…</p>
  const max = Math.max(1, ...f.months.map((m) => Math.max(m.target, m.closed + m.pipeline)))
  const sum = (k) => f.months.reduce((t, m) => t + m[k], 0)
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[165px]" />
        <CurrencySelect value={cur} onChange={setCur} meta={meta} />
        <select className="input w-[130px]" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
          {[1, 3, 6, 12].map((n) => <option key={n} value={n}>{n}개월</option>)}
        </select>
        <span className="text-[12px] text-slate-500">
          수주 = 마감한 건 · 확정 = 협상 단계 · 유력 = 견적+협상 · 파이프라인 = 진행 중 전체 · 가중 = 금액×확률 (마감 예정일 기준, {cur} 건만)
        </span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {[['목표', sum('target')], ['수주', sum('closed')], ['수주+확정', sum('closed') + sum('commit')],
          ['수주+유력', sum('closed') + sum('best_case')], ['가중 예측', sum('weighted')]].map(([k, v]) => (
          <div key={k} className="rounded border px-3 py-2.5" style={{ borderColor: 'var(--border)' }}>
            <div className="text-[12px] text-slate-500">{k}</div>
            <div className="text-[18px] font-bold">{money(v, cur)}</div>
            {k !== '목표' && sum('target') > 0 && <div className="text-[11.5px] text-slate-500">목표의 {pct(v, sum('target'))}%</div>}
          </div>
        ))}
      </div>
      <table className="table table-keep">
        <thead><tr><th>월</th><th className="w-[38%]">목표 · 예측</th><th className="text-right">목표</th><th className="text-right">수주</th>
          <th className="text-right">확정</th><th className="text-right">유력</th><th className="text-right">파이프라인</th><th className="text-right">가중</th><th className="text-right">달성률</th></tr></thead>
        <tbody>
          {f.months.map((m) => (
            <tr key={`${m.year}-${m.month}`}>
              <td className="whitespace-nowrap font-semibold">{m.year}.{String(m.month).padStart(2, '0')}</td>
              <td>
                <div className="relative h-5 rounded bg-slate-100">
                  <div className="absolute inset-y-0 left-0 rounded-l bg-sky-200" style={{ width: `${((m.closed + m.pipeline) / max) * 100}%` }} title="수주 + 파이프라인" />
                  <div className="absolute inset-y-0 left-0 rounded-l bg-amber-300" style={{ width: `${((m.closed + m.best_case) / max) * 100}%` }} title="수주 + 유력" />
                  <div className="absolute inset-y-0 left-0 rounded-l bg-green-500" style={{ width: `${(m.closed / max) * 100}%` }} title="수주" />
                  {m.target > 0 && <div className="absolute inset-y-[-3px] w-[2px] bg-red-600" style={{ left: `${(m.target / max) * 100}%` }} title={`목표 ${money(m.target, cur)}`} />}
                </div>
              </td>
              <td className="text-right">{m.target ? short(m.target, cur) : '-'}</td>
              <td className="text-right font-semibold text-green-700">{short(m.closed, cur)}</td>
              <td className="text-right">{short(m.commit, cur)}</td>
              <td className="text-right">{short(m.best_case, cur)}</td>
              <td className="text-right">{short(m.pipeline, cur)}</td>
              <td className="text-right">{short(m.weighted, cur)}</td>
              <td className="text-right">{pct(m.closed, m.target) == null ? '-' : `${pct(m.closed, m.target)}%`}</td>
            </tr>
          ))}
          {f.overdue.count > 0 && (
            <tr className="text-red-700">
              <td className="whitespace-nowrap">마감일 지남</td>
              <td className="text-[12px]">진행 중인데 마감 예정일이 지난 {f.overdue.count}건 — 날짜를 다시 잡거나 종료하세요</td>
              <td /><td /><td className="text-right">{short(f.overdue.commit, cur)}</td><td className="text-right">{short(f.overdue.best_case, cur)}</td>
              <td className="text-right">{short(f.overdue.pipeline, cur)}</td><td className="text-right">{short(f.overdue.weighted, cur)}</td><td />
            </tr>
          )}
        </tbody>
      </table>
      <div className="flex gap-4 text-[12px] text-slate-500">
        <span><i className="mr-1 inline-block h-2.5 w-2.5 bg-green-500" />수주</span>
        <span><i className="mr-1 inline-block h-2.5 w-2.5 bg-amber-300" />+유력</span>
        <span><i className="mr-1 inline-block h-2.5 w-2.5 bg-sky-200" />+파이프라인</span>
        <span><i className="mr-1 inline-block h-2.5 w-[2px] bg-red-600" /> 목표</span>
      </div>
      {!owner && f.owners.length > 0 && (
        <div>
          <h3 className="mb-2 text-[14px] font-bold">담당자별 (위 기간 합계)</h3>
          <table className="table">
            <thead><tr><th>담당</th><th className="text-right">건수</th><th className="text-right">수주</th><th className="text-right">확정</th><th className="text-right">유력</th><th className="text-right">파이프라인</th><th className="text-right">가중</th></tr></thead>
            <tbody>
              {f.owners.map((r) => (
                <tr key={r.owner_id ?? 0}>
                  <td>{r.owner_name}</td><td className="text-right">{r.count}</td>
                  <td className="text-right">{money(r.closed, cur)}</td><td className="text-right">{money(r.commit, cur)}</td>
                  <td className="text-right">{money(r.best_case, cur)}</td><td className="text-right">{money(r.pipeline, cur)}</td>
                  <td className="text-right font-semibold">{money(r.weighted, cur)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

function Targets() {
  const meta = useMeta()
  const { can } = useAuth()
  const manage = can('sales.manage')
  const [year, setYear] = useState(thisYear())
  const [cur, setCur] = useState('KRW')
  const [t, setT] = useState(null)
  const [edit, setEdit] = useState(null) // {owner_id(문자열 'team'|id): [12]}
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const load = () => api('/sales/targets', { params: { year, currency: cur } }).then((r) => { setT(r); setEdit(null) }).catch((e) => setError(e.message))
  useEffect(() => { load() }, [year, cur])
  if (error && !t) return <p className="text-sm text-red-600">{error}</p>
  if (!t) return <p className="text-slate-500">불러오는 중…</p>
  // 팀 목표를 안 넣었으면 담당자 목표 합을 보여 줌 (입력할 때는 팀 칸 그대로)
  const teamSum = t.team.targets.every((v) => !v)
  const team = teamSum && !edit ? { ...t.team, owner_name: '팀 전체 (담당자 합)', targets: t.team.targets.map((_, i) => t.rows.reduce((s, r) => s + r.targets[i], 0)) } : t.team
  const rows = [team, ...t.rows]
  const keyOf = (r) => (r.owner_id == null ? 'team' : String(r.owner_id))
  const startEdit = () => setEdit(Object.fromEntries(rows.map((r) => [keyOf(r), r.targets.map((v) => (v ? String(v) : ''))])))
  const save = async () => {
    setBusy(true)
    setError('')
    try {
      await api('/sales/targets', { method: 'PUT', body: { year, currency: cur, rows: Object.entries(edit).map(([k, ms]) => ({
        owner_id: k === 'team' ? null : Number(k), months: ms.map((v) => Number(v) || 0) })) } })
      load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  const total = (a) => a.reduce((s, v) => s + (Number(v) || 0), 0)
  const nowM = thisYear() === year ? Number(thisMonth().slice(5)) - 1 : 11
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <select className="input w-[115px]" value={year} onChange={(e) => setYear(Number(e.target.value))}>
          {[-2, -1, 0, 1].map((d) => thisYear() + d).map((y) => <option key={y} value={y}>{y}년</option>)}
        </select>
        <CurrencySelect value={cur} onChange={setCur} meta={meta} />
        <span className="text-[12px] text-slate-500">실적 = 그 달에 수주로 마감한 기회 금액 ({cur} 건만, 환산 안 함). 팀 목표를 비우면 담당자 목표 합을 씁니다.</span>
        <div className="ml-auto flex flex-wrap gap-2">
          {manage && !edit && <button className="btn-primary" onClick={startEdit}>목표 입력</button>}
          {edit && <><button className="btn-secondary" onClick={() => setEdit(null)} disabled={busy}>취소</button><button className="btn-primary" onClick={save} disabled={busy}>저장</button></>}
        </div>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="overflow-x-auto">
        <table className="table table-keep text-[12.5px]">
          <thead>
            <tr><th className="sticky left-0 bg-white">담당</th><th />{Array.from({ length: 12 }, (_, i) => <th key={i} className="text-right">{i + 1}월</th>)}<th className="text-right">연간</th><th className="text-right">누계 달성</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const k = keyOf(r)
              const tg = edit ? edit[k] : r.targets
              const ytdT = total(tg.slice(0, nowM + 1))
              const ytdA = total(r.actual.slice(0, nowM + 1))
              return [
                <tr key={`${k}t`} className={r.owner_id == null ? 'bg-slate-50 font-semibold' : ''}>
                  <td rowSpan={2} className="sticky left-0 whitespace-nowrap bg-inherit align-top">{r.owner_name}</td>
                  <td className="whitespace-nowrap text-slate-500">목표</td>
                  {tg.map((v, i) => (
                    <td key={i} className="text-right">
                      {edit ? <input className="input w-[105px] px-1 py-0.5 text-right text-[12px]" type="number" min="0" step="any" value={v}
                        onChange={(e) => setEdit({ ...edit, [k]: tg.map((x, j) => (j === i ? e.target.value : x)) })} />
                        : (Number(v) ? short(Number(v), cur) : '')}
                    </td>
                  ))}
                  <td className="text-right">{short(total(tg), cur)}</td>
                  <td rowSpan={2} className="text-right align-middle text-[14px] font-bold">{pct(ytdA, ytdT) == null ? '-' : `${pct(ytdA, ytdT)}%`}</td>
                </tr>,
                <tr key={`${k}a`} className={r.owner_id == null ? 'bg-slate-50' : ''}>
                  <td className="whitespace-nowrap text-slate-500">실적</td>
                  {r.actual.map((v, i) => {
                    const p = pct(v, Number(tg[i]) || 0)
                    return <td key={i} className={`text-right ${p == null ? '' : p >= 100 ? 'text-green-700' : i <= nowM ? 'text-red-600' : ''}`}>{v ? short(v, cur) : ''}</td>
                  })}
                  <td className="text-right">{short(total(r.actual), cur)}</td>
                </tr>,
              ]
            })}
            {!t.rows.length && <tr><td colSpan={16}><Empty>M.SALES 사용자가 없습니다.</Empty></td></tr>}
          </tbody>
        </table>
      </div>
      {!manage && <p className="text-[12px] text-slate-500">목표 입력은 관리자만 할 수 있습니다.</p>}
    </div>
  )
}
