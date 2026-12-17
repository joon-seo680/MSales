import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, confirmDelete, downloadPost } from '../api'
import { useAuth } from '../auth'
import { Bars } from './Bars'
import { Empty, ListHeader, Loading, ObjIcon, Section, fmtDate, moneyList, moneySf, useMeta } from './common'
import { fmtDateTime } from '../time'

// 새 보고서 (SNU 앱·Salesforce 와 같은 순서): 유형 선택 → 열·기간·그룹·필터 → 미리 보기 → 이름 붙여 저장 → 저장한 보고서 화면
const NO_VALUE = new Set(['empty', 'not_empty'])
const isNum = (k) => k === 'money' || k === 'number'
const isDay = (k) => k === 'date' || k === 'datetime'
const cellText = (c, v, cur) => (v == null ? '' : c.kind === 'money' ? moneySf(v, cur || 'KRW') : c.kind === 'number' ? Number(v).toLocaleString('ko-KR') : v)
const NOTE = {
  lead: '잠재 고객(리드) 목록 — 경로·상태·담당자별로 봅니다.', account: '계정 목록 — 유형·국가·담당자별로 봅니다.',
  opportunity: '기회 — 단계·금액(통화별)·마감 예정일로 봅니다.', quote: '견적 — 상태·금액(통화별)·견적일로 봅니다.',
  order: '수주 — 납기·선적·금액(통화별)으로 봅니다.', activity: '통화·미팅·이메일·업무·메모 — 담당자·계정별 활동량을 봅니다.',
  case: '고객의 소리(VOC) — 상태·중요도·유형별로 봅니다.', project: '프로젝트 — 상태·일정·진행률로 봅니다.',
}

function useTypes() {
  const [T, setT] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => { api('/sales/report-builder/types').then(setT).catch((e) => setError(e.message)) }, [])
  return [T, error]
}
const runReport = (type, cfg) => api('/sales/report-builder/run', { method: 'POST', body: { report_type: type, config: cfg } })

// /sales/reports/new — 유형을 고르기 전에는 유형 목록
export function ReportNew() {
  const [sp] = useSearchParams()
  const [T, error] = useTypes()
  if (!T) return <Loading error={error} />
  const t = T.types.find((x) => x.key === sp.get('type'))
  if (t) return <Editor key={t.key} T={T} t={t} />
  return (
    <>
      <ListHeader type="forecast" label="보고서" title="새 보고서 — 보고서 유형 선택" note="어떤 레코드를 볼지 먼저 고릅니다. 유형에 따라 쓸 수 있는 열·필터가 달라집니다.">
        <Link className="btn-secondary" to="/sales/reports">취소</Link>
      </ListHeader>
      <div className="card grid gap-3 p-4 sm:grid-cols-2 xl:grid-cols-4">
        {T.types.map((x) => (
          <Link key={x.key} to={`/sales/reports/new?type=${x.key}`} className="flex gap-3 rounded-md border px-3.5 py-3 transition hover:bg-slate-50" style={{ borderColor: 'var(--border)' }}>
            <ObjIcon type={x.key} size={24} />
            <span><b className="text-[14.5px] text-info">{x.label}</b><span className="mt-0.5 block text-[12.5px] leading-snug text-slate-500">{NOTE[x.key]}</span></span>
          </Link>
        ))}
      </div>
    </>
  )
}

// /sales/reports/:id/edit
export function ReportEdit() {
  const { id } = useParams()
  const [T, error] = useTypes()
  const [rep, setRep] = useState(null)
  const [err, setErr] = useState('')
  useEffect(() => { setRep(null); api(`/sales/report-builder/saved/${id}`).then(setRep).catch((e) => setErr(e.message)) }, [id])
  const t = rep && T?.types.find((x) => x.key === rep.report_type)
  if (!t) return <Loading error={error || err} />
  return <Editor key={rep.id} T={T} t={t} rep={rep} />
}

// /sales/reports/:id — 열 때마다 저장한 조건으로 새로 집계한다
export function ReportView() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  const [T, typeError] = useTypes()
  const [rep, setRep] = useState(null)
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let live = true
    setRep(null); setR(null); setError('')
    api(`/sales/report-builder/saved/${id}`)
      .then((x) => { if (!live) return null; setRep(x); return runReport(x.report_type, x.config).then((y) => live && setR(y)) })
      .catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [id])
  if (!rep) return <Loading error={error} />
  const w = can('sales.write')
  const copy = () => api('/sales/report-builder/saved', { method: 'POST', body: { name: `${rep.name.slice(0, 96)} 사본`, report_type: rep.report_type, config: rep.config, is_shared: rep.mine && rep.is_shared, on_home: false } })
    .then((x) => navigate(`/sales/reports/${x.id}`)).catch((e) => setError(e.message))
  const del = async () => { if (await confirmDelete(`보고서 '${rep.name}'`, `/sales/report-builder/saved/${rep.id}`)) navigate('/sales/reports') }
  const note = [rep.config.description, `소유자 ${rep.owner_name ?? '(없음)'} · 수정 ${fmtDateTime(rep.updated_at)} · ${rep.is_shared ? '공유함' : '나만 보기'}`].filter(Boolean).join(' — ')
  return (
    <>
      <ListHeader type="forecast" label={`보고서 · ${rep.type_label}`} title={rep.name} note={note}>
        <Link className="btn-secondary" to="/sales/reports">보고서 목록</Link>
        {w && rep.mine && <Link className="btn-secondary" to={`/sales/reports/${rep.id}/edit`}>편집</Link>}
        {w && <button className="btn-secondary" onClick={copy}>복제</button>}
        {w && rep.mine && <button className="btn-secondary text-red-600" onClick={del}>삭제</button>}
      </ListHeader>
      {(error || typeError) && <p className="mb-3 text-sm text-red-600">{error || typeError}</p>}
      <div className="card p-4">{r && T ? <Result r={r} t={T.types.find((x) => x.key === rep.report_type)} T={T} meta={meta} name={rep.name} /> : !error && <Empty>불러오는 중…</Empty>}</div>
    </>
  )
}

function Editor({ T, t, rep }) {
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  // 처음에는 올해 자료만 (리드·계정은 전체)
  const [cfg, setCfg] = useState(() => rep?.config ?? { ...t.config, period: { ...t.config.period, key: ['lead', 'account'].includes(t.key) ? 'all' : 'this_year' } })
  const [f, setF] = useState({ name: rep?.name ?? '', is_shared: rep?.is_shared ?? true, on_home: rep?.on_home ?? false })
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (p) => setCfg({ ...cfg, ...p })
  const chart = cfg.chart === 'bar' && !!cfg.group_by
  const preview = () => { setBusy(true); setError(''); runReport(t.key, cfg).then(setR).catch((e) => setError(e.message)).finally(() => setBusy(false)) }
  const save = async (e) => {
    e.preventDefault()
    if (!f.name.trim()) return
    setBusy(true); setError('')
    try {
      const x = await api(rep ? `/sales/report-builder/saved/${rep.id}` : '/sales/report-builder/saved', { method: rep ? 'PUT' : 'POST', body: { ...f, on_home: f.on_home && chart, report_type: t.key, config: cfg } })
      navigate(`/sales/reports/${x.id}`)
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <>
      <ListHeader type="forecast" label={`${rep ? '보고서 편집' : '새 보고서'} · ${t.label}`} title={rep ? rep.name : `새 ${t.label} 보고서`} note={NOTE[t.key]}>
        {!rep && <Link className="btn-secondary" to="/sales/reports/new">유형 변경</Link>}
        <Link className="btn-secondary" to={rep ? `/sales/reports/${rep.id}` : '/sales/reports'}>취소</Link>
      </ListHeader>
      <form onSubmit={save} className="card mb-3 space-y-4 p-4">
        <div className="grid gap-4 lg:grid-cols-2">
          <Box title="열"><Columns t={t} cfg={cfg} set={set} /></Box>
          <Box title="기간 · 그룹 · 정렬"><Shape t={t} T={T} cfg={cfg} set={set} /></Box>
        </div>
        <Box title="필터"><Filters t={t} cfg={cfg} set={set} meta={meta} /></Box>
        <div className="rounded-md border p-3" style={{ borderColor: 'var(--border)' }}>
          <div className="flex flex-wrap items-end gap-2">
            <label className="w-full sm:w-[260px]"><span className="label">보고서 이름 <span className="text-red-600">*</span></span><input className="input" maxLength={100} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
            <label className="min-w-[200px] flex-1"><span className="label">설명</span><input className="input" maxLength={500} value={cfg.description ?? ''} onChange={(e) => set({ description: e.target.value })} /></label>
            <button type="button" className="btn-secondary" disabled={busy} onClick={preview}>미리 보기</button>
            {can('sales.write') && <button className="btn-primary" disabled={busy || !f.name.trim()} title={f.name.trim() ? undefined : '보고서 이름을 적어 주세요'}>저장</button>}
          </div>
          <div className="mt-2.5 flex flex-wrap gap-x-6 gap-y-1.5 text-[13px]">
            <label className="flex items-center gap-2"><input type="checkbox" checked={f.is_shared} onChange={(e) => setF({ ...f, is_shared: e.target.checked })} />다른 영업 담당자도 ‘모든 보고서’에서 보기 (고치기는 나만)</label>
            <label className={`flex items-center gap-2 ${chart ? '' : 'text-slate-400'}`}><input type="checkbox" disabled={!chart} checked={f.on_home && chart} onChange={(e) => setF({ ...f, on_home: e.target.checked })} />내 홈 화면에 차트로 올리기 (4개까지){!chart && ' — 그룹과 막대 차트를 고르면 쓸 수 있습니다'}</label>
          </div>
        </div>
        {error && <p className="text-sm text-red-600">{error}</p>}
      </form>
      <div className="card p-4" style={{ opacity: busy ? 0.6 : 1 }}>
        {r ? <Result r={r} t={t} T={T} meta={meta} name={f.name.trim() || `${t.label} 보고서`} /> : <Empty>조건을 고른 뒤 ‘미리 보기’를 누르면 결과가 여기에 나옵니다.</Empty>}
      </div>
    </>
  )
}

const Box = ({ title, children }) => (
  <fieldset className="min-w-0 rounded-md border px-3 pb-3" style={{ borderColor: 'var(--border)' }}><legend className="px-1.5 text-[13.5px] font-bold">{title}</legend>{children}</fieldset>
)
const Labeled = ({ label, children }) => <label className="min-w-0"><span className="label">{label}</span>{children}</label>
const Hint = ({ children }) => <p className="mb-2 text-[12.5px] text-slate-500">{children}</p>

function Columns({ t, cfg, set }) {
  const cs = cfg.columns
  const label = (k) => t.fields.find((f) => f.key === k)?.label
  const move = (i, d) => { const a = [...cs]; [a[i], a[i + d]] = [a[i + d], a[i]]; set({ columns: a }) }
  const arrow = 'px-1 text-slate-500 hover:text-slate-900 disabled:opacity-25'
  return (
    <>
      <Hint>표에 보일 필드를 고릅니다. 고른 순서대로 표시됩니다.</Hint>
      <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[13px] sm:grid-cols-3">
        {t.fields.map((f) => (
          <label key={f.key} className="flex items-center gap-1.5">
            <input type="checkbox" checked={cs.includes(f.key)} disabled={cs.length === 1 && cs[0] === f.key}
              onChange={(e) => set({ columns: e.target.checked ? [...cs, f.key] : cs.filter((x) => x !== f.key) })} />{f.label}
          </label>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap gap-1.5 text-[12.5px]">
        {cs.map((k, i) => (
          <span key={k} className="inline-flex items-center rounded-full border bg-slate-50 px-1 py-0.5" style={{ borderColor: 'var(--border)' }}>
            <button type="button" className={arrow} aria-label={`${label(k)} 앞으로`} disabled={!i} onClick={() => move(i, -1)}>‹</button>{label(k)}
            <button type="button" className={arrow} aria-label={`${label(k)} 뒤로`} disabled={i === cs.length - 1} onClick={() => move(i, 1)}>›</button>
          </span>
        ))}
      </div>
    </>
  )
}

function Shape({ t, T, cfg, set }) {
  const p = cfg.period
  const up = (x) => set({ period: { ...p, ...x } })
  const opts = (fs) => fs.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)
  return (
    <div className="space-y-3 pt-1">
      <div className="flex flex-wrap items-end gap-2">
        <Labeled label="기간 기준"><select className="input !w-[150px]" value={p.field} onChange={(e) => up({ field: e.target.value })}>{opts(t.fields.filter((f) => isDay(f.kind)))}</select></Labeled>
        <Labeled label="범위"><select className="input !w-[125px]" value={p.key} onChange={(e) => up({ key: e.target.value })}>{Object.entries(T.periods).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Labeled>
        {p.key === 'custom' && <>
          <Labeled label="부터"><input className="input !w-[150px]" type="date" value={p.from} onChange={(e) => up({ from: e.target.value })} /></Labeled>
          <Labeled label="까지"><input className="input !w-[150px]" type="date" value={p.to} onChange={(e) => up({ to: e.target.value })} /></Labeled>
        </>}
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Labeled label="그룹 기준 (행 그룹)">
          <select className="input !w-[170px]" value={cfg.group_by ?? ''} onChange={(e) => set({ group_by: e.target.value || null, ...(e.target.value ? {} : { chart: 'none' }) })}>
            <option value="">그룹 없음</option>{t.fields.filter((f) => f.groupable).map((f) => <option key={f.key} value={f.key}>{f.label}{isDay(f.kind) ? ' (월별)' : ''}</option>)}
          </select>
        </Labeled>
        <Labeled label="차트"><select className="input !w-[150px]" disabled={!cfg.group_by} value={cfg.chart} onChange={(e) => set({ chart: e.target.value })}><option value="none">없음</option><option value="bar">가로 막대</option></select></Labeled>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <Labeled label="정렬"><select className="input !w-[150px]" value={cfg.sort.field} onChange={(e) => set({ sort: { ...cfg.sort, field: e.target.value } })}>{opts(t.fields)}</select></Labeled>
        <select className="input !w-[112px]" aria-label="정렬 방향" value={cfg.sort.dir} onChange={(e) => set({ sort: { ...cfg.sort, dir: e.target.value } })}><option value="asc">오름차순</option><option value="desc">내림차순</option></select>
      </div>
      {!cfg.group_by && <p className="text-[12.5px] text-slate-500">차트는 그룹 기준을 고르면 쓸 수 있습니다.</p>}
    </div>
  )
}

function Filters({ t, cfg, set, meta }) {
  const fs = cfg.filters
  const up = (i, x) => set({ filters: fs.map((f, j) => (j === i ? { ...f, ...x } : f)) })
  const blank = (key) => { const f = t.fields.find((x) => x.key === key); return { field: key, op: Object.keys(f.ops)[0], value: '' } }
  return (
    <>
      <Hint>모든 조건을 동시에 만족하는(AND) 레코드만 보입니다. 담당자 필터의 ‘나’는 보는 사람 기준입니다.</Hint>
      <div className="space-y-2">
        {!fs.length && <p className="text-[13px] text-slate-500">필터 없음</p>}
        {fs.map((f, i) => {
          const d = t.fields.find((x) => x.key === f.field)
          if (!d) return null
          const v = { className: 'input !w-full sm:!w-[240px]', 'aria-label': '값', value: f.value, onChange: (e) => up(i, { value: e.target.value }) }
          return (
            <div key={i} className="flex flex-wrap items-center gap-1.5">
              <select className="input !w-[160px]" aria-label="필드" value={f.field} onChange={(e) => up(i, blank(e.target.value))}>{t.fields.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select>
              <select className="input !w-[140px]" aria-label="비교" value={f.op} onChange={(e) => up(i, { op: e.target.value })}>{Object.entries(d.ops).map(([k, x]) => <option key={k} value={k}>{x}</option>)}</select>
              {!NO_VALUE.has(f.op) && (
                d.kind === 'enum' ? <select {...v}><option value="">고르세요</option>{Object.entries(d.options).map(([k, x]) => <option key={k} value={k}>{x}</option>)}</select>
                  : d.kind === 'user' ? <select {...v}><option value="">고르세요</option><option value="__me__">나</option>{(meta?.owners ?? []).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
                    : <input {...v} type={isDay(d.kind) ? 'date' : isNum(d.kind) ? 'number' : 'text'} step="any" />)}
              <button type="button" aria-label="필터 지우기" className="px-2 text-slate-400 hover:text-red-600" onClick={() => set({ filters: fs.filter((_, j) => j !== i) })}>✕</button>
            </div>
          )
        })}
        <button type="button" className="btn-secondary" disabled={fs.length >= 10} onClick={() => set({ filters: [...fs, blank(t.fields[0].key)] })}>+ 필터 추가</button>
      </div>
    </>
  )
}

// 실행한 조건을 짧은 글로 (결과 위 둥근 표시)
function describe(r, t, T, meta) {
  const c = r.config
  const field = (k) => t.fields.find((f) => f.key === k)
  const out = [`${field(c.period.field).label}: ${T.periods[c.period.key]}${r.date_from || r.date_to ? ` (${fmtDate(r.date_from)} ~ ${fmtDate(r.date_to)})` : ''}`]
  if (c.group_by) out.push(`그룹: ${field(c.group_by).label}`)
  out.push(`정렬: ${field(c.sort.field).label} ${c.sort.dir === 'asc' ? '오름차순' : '내림차순'}`)
  c.filters.forEach((f) => {
    const d = field(f.field)
    if (!NO_VALUE.has(f.op) && f.value === '') return
    const v = d.kind === 'enum' ? d.options[f.value] ?? f.value
      : d.kind === 'user' ? (f.value === '__me__' ? '나' : meta?.owners.find((o) => String(o.id) === f.value)?.name ?? '예전 담당자') : f.value
    out.push(NO_VALUE.has(f.op) ? `${d.label} ${d.ops[f.op]}` : `${d.label}: ${v} (${d.ops[f.op]})`)
  })
  return out
}

// 엑셀: 화면의 표 그대로. 그룹은 첫 열로, 금액은 통화와 숫자 칸으로 나눈다 (소계·총계는 통화마다 한 줄)
function toExcel(r, groupLabel, title) {
  const g = r.groups.length > 0
  const columns = [...(g ? [groupLabel] : []), ...r.columns.flatMap((c) => (c.kind === 'money' ? [`${c.label} 통화`, c.label] : [c.label]))]
  const line = (x) => [...(g ? [x.group] : []), ...x.cells.flatMap((v, i) => (r.columns[i].kind === 'money' ? [x.currency ?? '', v ?? ''] : [v ?? '']))]
  const sums = (label, amount) => {
    const list = moneyList(amount)
    const at = columns.findIndex((c, i) => i > 0 && columns[i - 1] === `${c} 통화`)
    return (at > 0 && list.length ? list : [[]]).map(([cur, v], k) => columns.map((_, i) => (cur && i === at - 1 ? cur : cur && i === at ? v : i === 0 && !k ? label : '')))
  }
  const rows = g ? r.groups.flatMap((x) => [...r.rows.filter((y) => y.group === x.label).map(line), ...sums(`${x.label} 소계 (${x.count}건)`, x.amount)]) : r.rows.map(line)
  return downloadPost('/export/table', { title, columns, rows: [...rows, ...sums(`총계 (${r.total}건)`, r.amount)], head: null })
}

// 결과: 조건 표시 · 막대 차트 · 표(그룹 머리·소계·총계) · 엑셀
function Result({ r, t, T, meta, name }) {
  const [by, setBy] = useState('count')
  const [error, setError] = useState('')
  const curs = moneyList(r.amount).map(([c]) => c)
  const measure = curs.includes(by) ? by : 'count'
  const num = (c) => (isNum(c.kind) ? 'whitespace-nowrap text-right' : isDay(c.kind) ? 'whitespace-nowrap' : '')
  const hasMoney = r.columns.some((c) => c.kind === 'money')
  const totals = (label, count, amount, cls) => (
    <tr className={cls}>
      {r.columns.map((c, i) => (
        <td key={c.key} className={num(c)}>
          {i === 0 && <span className="whitespace-nowrap">{label} ({count.toLocaleString()}건)</span>}
          {c.kind === 'money' && moneyList(amount).map(([cur, v]) => <div key={cur}>{moneySf(v, cur)}</div>)}
        </td>
      ))}
    </tr>
  )
  const row = (x) => (
    <tr key={x.id}>
      {x.cells.map((v, i) => {
        const text = cellText(r.columns[i], v, x.currency)
        return <td key={i} className={num(r.columns[i])}>{i || !x.link ? text : <Link className="text-info hover:underline" to={x.link}>{text || '(빈 값)'}</Link>}</td>
      })}
    </tr>
  )
  const inGroup = new Map()
  if (r.groups.length) r.rows.forEach((x) => { if (!inGroup.has(x.group)) inGroup.set(x.group, []); inGroup.get(x.group).push(x) })
  const groupLabel = t.fields.find((f) => f.key === r.config.group_by)?.label
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start gap-2 border-b pb-3" style={{ borderColor: 'var(--border)' }}>
        <div className="min-w-0">
          <p className="text-[13px] text-slate-500">{r.type_label} 보고서 · 총 <b className="text-slate-900">{r.total.toLocaleString()}</b>건</p>
          <ul className="mt-1.5 flex flex-wrap gap-1.5 text-[12.5px]">{describe(r, t, T, meta).map((x) => <li key={x} className="rounded-full border bg-slate-50 px-2.5 py-0.5" style={{ borderColor: 'var(--border)' }}>{x}</li>)}</ul>
        </div>
        <button type="button" className="btn-secondary ml-auto" disabled={!r.rows.length} onClick={() => { setError(''); toExcel(r, groupLabel, name).catch((e) => setError(e.message)) }}>엑셀 내려받기</button>
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {r.truncated && <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-[12.5px] text-amber-900">결과가 많아 표에는 앞의 {r.rows.length.toLocaleString()}건만 나옵니다. 건수·소계·총계·차트는 전체 {r.total.toLocaleString()}건 기준입니다.</p>}
      {r.config.chart === 'bar' && r.groups.length > 0 && (
        <section className="rounded-md border p-3" style={{ borderColor: 'var(--border)' }}>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h3 className="text-[13.5px] font-bold">{groupLabel}별 {measure === 'count' ? '건수' : `${measure} 금액`}</h3>
            {curs.length > 0 && <select className="input ml-auto !w-[150px] !py-1 text-[12.5px]" aria-label="막대 기준" value={measure} onChange={(e) => setBy(e.target.value)}><option value="count">건수</option>{curs.map((c) => <option key={c} value={c}>{c} 금액</option>)}</select>}
          </div>
          <Bars groups={r.groups} by={measure} />
        </section>
      )}
      {!r.total ? <Empty>조건에 맞는 레코드가 없습니다. 기간이나 필터를 바꿔 보세요.</Empty> : (
        <div className="max-h-[75vh] overflow-auto">
          <table className="table table-keep">
            <thead className="sticky top-0"><tr>{r.columns.map((c) => <th key={c.key} className={isNum(c.kind) ? 'text-right' : ''}>{c.label}</th>)}</tr></thead>
            {r.groups.map((g) => (
              <tbody key={g.label}>
                <tr className="bg-slate-100"><td colSpan={r.columns.length} className="font-bold">{groupLabel}: {g.label} ({g.count.toLocaleString()}건)</td></tr>
                {(inGroup.get(g.label) ?? []).map(row)}
                {hasMoney && totals('소계', g.count, g.amount, 'bg-slate-50 font-semibold')}
              </tbody>
            ))}
            {!r.groups.length && <tbody>{r.rows.map(row)}</tbody>}
            <tbody>{totals('총계', r.total, r.amount, 'bg-slate-100 font-bold')}</tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// 홈: 내가 올린 보고서 차트
export function HomeReports() {
  const [rows, setRows] = useState([])
  useEffect(() => { api('/sales/report-builder/home').then(setRows).catch(() => {}) }, [])
  if (!rows.length) return null
  return (
    <div className="mt-3 grid items-start gap-3 lg:grid-cols-2">
      {rows.map((r) => (
        <Section key={r.id} type="forecast" title={r.name} count={r.total} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to={`/sales/reports/${r.id}`}>열기 →</Link>}>
          <div className="px-4 py-3">{r.groups.length ? <Bars groups={r.groups} limit={8} /> : <Empty>자료가 없습니다.</Empty>}</div>
        </Section>
      ))}
    </div>
  )
}
