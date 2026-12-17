import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigationType } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Pager, { remember, usePaged } from '../components/Pager'
import { fmtDateTimeSf } from '../time'
import { NONE, choices, filterRows, isOn, sortRows } from './listCalc'
import { Empty, ListHeader, urlQ } from './common'

// Salesforce 모양의 목록 화면 (리드·계정이 함께 쓴다): 목록 고르기 · 모든 열 정렬 · 모든 열 검색 · 열별 필터

// 고정한 목록 (사람마다·메뉴마다 하나). 이 브라우저에만 남는다
const pins = {
  get(k) {
    try { return localStorage.getItem(k) } catch { return null }
  },
  set(k, v) {
    try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k) } catch { /* 무시 */ }
  },
}

// 목록 이름 옆의 핀: 누르면 지금 목록을 고정, 고정된 목록에서 다시 누르면 해제
function PinButton({ on, onClick }) {
  const tip = on ? '고정된 목록입니다. 누르면 고정을 해제합니다.' : '이 목록 고정: 메뉴를 누르면 이 목록이 먼저 열립니다.'
  return (
    <button type="button" aria-pressed={on} aria-label="이 목록 고정" title={tip} onClick={onClick}
      className={`grid h-7 w-7 flex-none place-items-center rounded border ${on ? 'border-transparent bg-info text-white' : 'bg-white text-slate-500 hover:text-info'}`} style={on ? undefined : { borderColor: 'var(--border)' }}>
      <svg viewBox="0 0 24 24" className="h-4 w-4" fill={on ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M9 3h6l-1 7 4 4H6l4-4z" /><path d="M12 14v7" />
      </svg>
    </button>
  )
}

// 목록 이름을 누르면 열리는 목록 고르기
function ViewPicker({ views, view, pinned, onPick }) {
  const [open, setOpen] = useState(false)
  const [find, setFind] = useState('')
  const box = useRef(null)
  const btn = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    setFind('')
    const out = (e) => { if (!box.current?.contains(e.target)) setOpen(false) }
    const esc = (e) => { if (e.key === 'Escape') { setOpen(false); btn.current?.focus() } }
    document.addEventListener('mousedown', out)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', out); document.removeEventListener('keydown', esc) }
  }, [open])
  const shown = views.filter((v) => v.label.replace(/\s/g, '').includes(find.replace(/\s/g, '')))
  const pick = (v) => { onPick(v.key); setOpen(false); btn.current?.focus() }
  return (
    <span ref={box} className="relative inline-block">
      <button ref={btn} type="button" className="flex items-center gap-1.5 text-left hover:text-info" aria-haspopup="true" aria-expanded={open} onClick={() => setOpen(!open)}>
        <span>{view.label}</span>
        <svg viewBox="0 0 10 6" className="h-1.5 w-2.5 flex-none" aria-hidden="true"><path d="M0 0h10L5 6z" fill="currentColor" /></svg>
      </button>
      {open && (
        <div className="absolute left-0 top-full z-30 mt-2 w-[320px] max-w-[calc(100vw-96px)] rounded-md border bg-white py-2 text-[13px] font-normal text-slate-800 shadow-lg" style={{ borderColor: 'var(--border)' }}>
          <div className="px-2 pb-1">
            <input className="input" autoFocus placeholder="목록 검색…" aria-label="목록 검색" value={find} onChange={(e) => setFind(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && shown.length) { e.preventDefault(); pick(shown[0]) } }} />
          </div>
          {[...new Set(views.map((v) => v.group))].map((g) => {
            const items = shown.filter((v) => v.group === g)
            return items.length > 0 && (
              <div key={g}>
                <div className="px-3 pb-1 pt-2 font-bold">{g}</div>
                {items.map((v) => (
                  <button key={v.key} type="button" aria-current={v.key === view.key || undefined} onClick={() => pick(v)}
                    className={`flex w-full items-center gap-2 px-3 py-1.5 text-left hover:bg-slate-100 focus:bg-slate-100 ${v.key === view.key ? 'bg-slate-100' : ''}`}>
                    <span className="w-4 flex-none text-center">{v.key === view.key ? '✓' : ''}</span><span>{v.label}{v.key === pinned && <span className="text-slate-500"> (고정 목록)</span>}</span>
                  </button>
                ))}
              </div>
            )
          })}
          {!shown.length && <p className="px-3 py-2 text-slate-500">맞는 목록이 없습니다.</p>}
        </div>
      )}
    </span>
  )
}

// 자리가 모자라면 날짜와 시각 사이에서만 줄을 바꾼다
export function When({ v }) {
  const [, d, t] = /^(.*\.) (.*)$/.exec(fmtDateTimeSf(v)) ?? [null, fmtDateTimeSf(v), '']
  return <><span className="whitespace-nowrap">{d}</span> <span className="whitespace-nowrap">{t}</span></>
}

// 열 제목: 누르면 오름차순 ↔ 내림차순
function SortTh({ col, sort, onSort }) {
  const dir = sort?.key === col.key ? sort.dir : null
  return (
    <th aria-sort={dir ? (dir === 'asc' ? 'ascending' : 'descending') : 'none'} className={col.narrow ? 'w-[92px] whitespace-normal text-center' : col.wrap ? 'max-2xl:w-[96px] max-2xl:!whitespace-normal' : ''}>
      <button type="button" onClick={() => onSort(col.key)} title={`${col.label} ${dir === 'asc' ? '내림차순' : '오름차순'}으로 정렬`}
        className={`group inline-flex items-center gap-1 hover:text-info ${col.narrow ? 'text-center' : 'text-left'} ${dir ? 'text-slate-800' : ''}`}>
        {col.label}
        <svg viewBox="0 0 8 12" className={`h-3 w-2 flex-none ${dir ? 'text-info' : 'text-slate-400 group-hover:text-info'}`} aria-hidden="true">
          {dir !== 'desc' && <path d="M4 0 8 5H0z" fill="currentColor" />}
          {dir !== 'asc' && <path d="M4 12 0 7h8z" fill="currentColor" />}
        </svg>
      </button>
    </th>
  )
}

// 열마다 거르기. 고르기의 건수는 지금 목록(거르기 전) 기준
function FilterPanel({ id: pid, columns, rows, filters, setFilter }) {
  const opts = useMemo(() => Object.fromEntries(columns.filter((c) => c.type === 'pick' || c.suggest).map((c) => [c.key, choices(rows, c)])), [columns, rows])
  return (
    <div id={pid} className="grid gap-x-3 gap-y-2 border-b bg-slate-50 px-4 py-3 sm:grid-cols-2 lg:grid-cols-4" style={{ borderColor: 'var(--border)' }}>
      {columns.map((c) => {
        const v = filters[c.key]
        const id = `${pid}-${c.key}`
        return (
          <div key={c.key}>
            <label className="label" htmlFor={id}>{c.label}</label>
            {c.type === 'date' && (
              <div className="flex items-center gap-1">
                <input id={id} type="date" className="input min-w-0 px-2" aria-label={`${c.label} 시작`} value={v?.from ?? ''} max={v?.to || undefined} onChange={(e) => setFilter(c.key, { ...v, from: e.target.value })} />
                <span>~</span>
                <input type="date" className="input min-w-0 px-2" aria-label={`${c.label} 끝`} value={v?.to ?? ''} min={v?.from || undefined} onChange={(e) => setFilter(c.key, { ...v, to: e.target.value })} />
              </div>
            )}
            {c.type === 'text' && <input id={id} className="input" list={c.suggest ? `${id}-list` : undefined} placeholder="일부만 적어도 됩니다" value={v ?? ''} onChange={(e) => setFilter(c.key, e.target.value)} />}
            {c.suggest && <datalist id={`${id}-list`}>{opts[c.key].filter(([k]) => k !== NONE).map(([k, n]) => <option key={k} value={k}>{n}건</option>)}</datalist>}
            {c.type === 'pick' && (
              <select id={id} className="input" value={v ?? ''} onChange={(e) => setFilter(c.key, e.target.value)}>
                <option value="">전체</option>
                {opts[c.key].map(([k, n]) => <option key={k} value={k}>{k === NONE ? '(비어 있음)' : k} ({n.toLocaleString()})</option>)}
                {v && !opts[c.key].some(([k]) => k === v) && <option value={v}>{v === NONE ? '(비어 있음)' : v} (0)</option>}
              </select>
            )}
          </div>
        )
      })}
    </div>
  )
}

// name: 기억할 때 쓰는 이름(sales-leads 등). columns: 열 정의(listCalc.js). cells: 열마다 칸 내용.
// views: { key, label, group, params 서버 조건, prep 받은 뒤 거르기, sort 처음 정렬(null = 받은 순서, 이름은 sortLabel), filter 거르는 기준 안내, empty 빈 안내, columns 이 목록만의 열, render 다른 화면 }
export default function ListView({ name, type, url, views, columns: baseColumns, cells, haystack, searchHint, defaultSort, startView, numbered, empty, children }) {
  const { user } = useAuth()
  const linked = urlQ() // 전체 검색에서 넘어오면 모든 자료에서 그 검색어로만 찾는다
  const back = useNavigationType() === 'POP' // 뒤로 가기·새로고침이면 보던 목록, 메뉴로 들어오면 고정한 목록부터
  const pinKey = `${name}:pin:${user.id}`
  const [pinned, setPinned] = useState(() => { const k = pins.get(pinKey); return views.some((v) => v.key === k) ? k : null })
  const [viewKey, setViewKey] = useState(() => {
    if (startView || linked) return startView || 'all'
    const last = remember.get(`${name}:view`)
    if (!pinned || (back && last)) return last || views[0].key
    if (last !== pinned) { remember.set(`${name}:view`, pinned); remember.set(`page:${name}`, '1') }
    return pinned
  })
  const togglePin = () => { const k = pinned === viewKey ? null : viewKey; pins.set(pinKey, k); setPinned(k) }
  const view = views.find((v) => v.key === viewKey) ?? views[0]
  const columns = view.columns ?? baseColumns
  const [q, setQState] = useState(() => linked || remember.get(`${name}:q`) || '')
  const [filters, setFilters] = useState(() => (linked ? {} : remember.json(`${name}:filters`, {})))
  const [showFilters, setShowFilters] = useState(() => !linked && Object.values(remember.json(`${name}:filters`, {})).some(isOn))
  const firstSort = (v) => {
    const first = v.sort === undefined ? defaultSort : v.sort
    const s = remember.json(`${name}:sort:${v.key}`, first)
    return s && !(v.columns ?? baseColumns).some((c) => c.key === s.key) ? first : s // 기억한 열이 이 목록에 없으면 처음 정렬로
  }
  const [sort, setSortState] = useState(() => firstSort(view))
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const seq = useRef(0)
  const hay = useMemo(() => new Map((rows ?? []).map((r) => [r, haystack(r)])), [rows])
  const shown = useMemo(() => rows && sortRows(columns, filterRows(columns, rows, hay, q, filters), sort), [columns, rows, hay, q, filters, sort])
  const pg = usePaged(shown, 20, name)
  useEffect(() => {
    const n = ++seq.current // 목록을 빨리 바꿔도 마지막에 고른 것만 보여 준다
    setError('')
    if (view.render) return
    api(url, { params: view.params })
      .then((r) => { if (n === seq.current) setRows(view.prep ? view.prep(r, user) : r) })
      .catch((e) => { if (n === seq.current) { setRows([]); setError(e.message) } })
  }, [viewKey])
  const pickView = (k) => {
    if (k === view.key) return
    remember.set(`${name}:view`, k)
    setRows(null)
    pg.setPage(1)
    setSortState(firstSort(views.find((v) => v.key === k)))
    setViewKey(k)
  }
  const setQ = (v) => { remember.set(`${name}:q`, v); pg.setPage(1); setQState(v) }
  const saveFilters = (f) => { remember.set(`${name}:filters`, f); pg.setPage(1); setFilters(f) }
  const setSort = (v) => { remember.set(`${name}:sort:${view.key}`, v); pg.setPage(1); setSortState(v) }
  const onSort = (key) => setSort({ key, dir: sort?.key === key && sort.dir === 'asc' ? 'desc' : 'asc' })
  const active = columns.filter((c) => isOn(filters[c.key]))
  const narrowed = active.length > 0 || !!q.trim()
  const sortLabel = sort ? `${columns.find((c) => c.key === sort.key)?.label} ${sort.dir === 'asc' ? '오름차순' : '내림차순'}` : view.sortLabel
  const pid = `${name}-filters`
  return (
    <>
      <ListHeader type={type} title={<span className="flex items-center gap-2"><ViewPicker views={views} view={view} pinned={pinned} onPick={pickView} /><PinButton on={pinned === view.key} onClick={togglePin} /></span>}>{children}</ListHeader>
      <div className="card p-0">
        {view.render ? view.render() : <>
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
          <span className="text-[12.5px] text-slate-500" role="status">
            {!rows ? '불러오는 중…' : <>항목 {shown.length.toLocaleString()}개{narrowed && ` (전체 ${rows.length.toLocaleString()}개 중)`} · 정렬 기준: {sortLabel}{(view.filter || active.length > 0) && ` · 필터 기준: ${[view.filter, ...active.map((c) => c.label)].filter(Boolean).join(', ')}`}</>}
          </span>
          <div className="ml-auto flex flex-wrap gap-2">
            <input type="search" className="input w-[290px]" placeholder="이 목록 검색 (모든 열)" aria-label="이 목록 검색"
              title={`${searchHint}에서 찾습니다. 낱말을 띄어 쓰면 모두 맞는 것만 나옵니다.`} value={q} onChange={(e) => setQ(e.target.value)} />
            <div className="flex">
              <select className="input w-[165px] rounded-r-none" aria-label="정렬 기준" value={sort?.key ?? ''} onChange={(e) => setSort(e.target.value ? { key: e.target.value, dir: sort?.dir ?? 'asc' } : null)}>
                {view.sort === null && <option value="">{view.sortLabel}</option>}
                {columns.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
              </select>
              <button type="button" className="btn-secondary whitespace-nowrap rounded-l-none border-l-0" disabled={!sort} title="오름차순·내림차순 바꾸기" onClick={() => setSort({ ...sort, dir: sort.dir === 'asc' ? 'desc' : 'asc' })}>
                {sort?.dir === 'desc' ? '↓ 내림차순' : '↑ 오름차순'}
              </button>
            </div>
            <button type="button" className="btn-secondary whitespace-nowrap" aria-expanded={showFilters} aria-controls={pid} onClick={() => setShowFilters(!showFilters)}>
              열별 필터{active.length > 0 && ` ${active.length}`} {showFilters ? '▴' : '▾'}
            </button>
            {narrowed && <button type="button" className="btn-secondary whitespace-nowrap" onClick={() => { setQ(''); saveFilters({}) }}>조건 지우기</button>}
          </div>
        </div>
        {showFilters && <FilterPanel id={pid} columns={columns} rows={rows ?? []} filters={filters} setFilter={(k, v) => saveFilters({ ...filters, [k]: v })} />}
        <div className="overflow-x-auto">
          <table className="table lg:[&_td]:px-2.5 lg:[&_th]:px-2.5">
            <thead><tr>{numbered && <th className="w-[52px] text-right"><span className="sr-only">번호</span></th>}{columns.map((c) => <SortTh key={c.key} col={c} sort={sort} onSort={onSort} />)}</tr></thead>
            <tbody>
              {pg.rows.map((r, i) => (
                <tr key={r.id}>
                  {numbered && <td className="text-right text-slate-500">{(pg.all ? 0 : pg.offset) + i + 1}</td>}
                  {columns.map((c) => cells[c.key](r))}
                </tr>
              ))}
              {shown && !shown.length && <tr><td colSpan={columns.length + (numbered ? 1 : 0)}>{error ? <p className="py-3 text-red-600">{error}</p>
                : <Empty>{narrowed && rows.length ? '조건에 맞는 자료가 없습니다. [조건 지우기]를 누르면 전체가 다시 나옵니다.' : view.empty ?? empty}</Empty>}</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
        </>}
      </div>
    </>
  )
}
