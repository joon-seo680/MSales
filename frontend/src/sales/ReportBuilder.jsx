import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { Bars } from './Bars'
import { Badge, Empty, ListHeader, Section, fmtDate, money, moneys, useMeta } from './common'

const NO_VALUE = new Set(['empty', 'not_empty'])
const cellText = (c, v, cur) => (v == null ? '' : c.kind === 'money' ? money(v, cur || 'KRW') : c.kind === 'number' ? Number(v).toLocaleString('ko-KR') : v)

// 보고서 작성기: 종류 → 열·조건·기간·묶기를 고르면 바로 아래에 결과. 이름을 붙여 저장·공유·홈 차트
export function ReportBuilder() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  const [T, setT] = useState(null)
  const [saved, setSaved] = useState([])
  const [rep, setRep] = useState(null) // 열어 놓은 저장 보고서
  const [type, setType] = useState('opportunity')
  const [cfg, setCfg] = useState(null)
  const [r, setR] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(null) // 'new' | 'update'
  const loadSaved = () => api('/sales/report-builder/saved').then(setSaved).catch((e) => setError(e.message))
  useEffect(() => { api('/sales/report-builder/types').then(setT).catch((e) => setError(e.message)); loadSaved() }, [])
  useEffect(() => {
    if (!T) return
    setError('')
    if (!id) { setRep(null); setCfg((c) => c ?? T.types.find((t) => t.key === type).config); return }
    api(`/sales/report-builder/saved/${id}`).then((x) => { setRep(x); setType(x.report_type); setCfg(x.config) }).catch((e) => setError(e.message))
  }, [T, id])
  // 조건을 고치면 잠깐 뒤에 다시 계산 (글자를 치는 동안 요청이 몰리지 않게)
  const key = JSON.stringify([type, cfg])
  useEffect(() => {
    if (!cfg) return undefined
    let live = true
    setBusy(true)
    const t = setTimeout(() => {
      api('/sales/report-builder/run', { method: 'POST', body: { report_type: type, config: cfg } })
        .then((x) => { if (live) { setR(x); setError('') } }).catch((e) => live && setError(e.message)).finally(() => live && setBusy(false))
    }, 350)
    return () => { live = false; clearTimeout(t) }
  }, [key])
  if (!T || !cfg) return error ? <p className="text-sm text-red-600">{error}</p> : <div className="p-4 text-slate-500">불러오는 중…</div>
  const t = T.types.find((x) => x.key === type)
  const set = (p) => setCfg({ ...cfg, ...p })
  const pickType = (k) => { if (id) navigate('/sales/report-builder'); setRep(null); setR(null); setType(k); setCfg(T.types.find((x) => x.key === k).config) }
  const w = can('sales.write')
  return (
    <>
      <ListHeader type="forecast" title={rep ? rep.name : '보고서 작성기'}>
        <select className="input w-[220px]" aria-label="저장한 보고서" value={id ?? ''} onChange={(e) => (e.target.value ? navigate(`/sales/report-builder/${e.target.value}`) : pickType(type))}>
          <option value="">{saved.length ? '저장한 보고서 열기…' : '저장한 보고서 없음'}</option>
          {saved.map((s) => <option key={s.id} value={s.id}>{s.name}{s.mine ? '' : ` (${s.owner_name})`}</option>)}
        </select>
        {rep && <button className="btn-secondary" onClick={() => pickType(type)}>새로 만들기</button>}
        {w && rep?.mine && <button className="btn-secondary text-red-600" onClick={async () => { if (await confirmDelete(`보고서 '${rep.name}'`, `/sales/report-builder/saved/${rep.id}`)) { loadSaved(); navigate('/sales/report-builder') } }}>삭제</button>}
        {w && rep?.mine && <button className="btn-primary" onClick={() => setSaving('update')}>저장</button>}
        {w && <button className={rep?.mine ? 'btn-secondary' : 'btn-primary'} onClick={() => setSaving('new')}>{rep ? '다른 이름으로 저장' : '저장'}</button>}
      </ListHeader>
      <div className="grid items-start gap-3 lg:grid-cols-[320px_minmax(0,1fr)]">
        <div className="card space-y-4">
          <div><label className="label" htmlFor="rb-type">종류</label><select id="rb-type" className="input" value={type} onChange={(e) => pickType(e.target.value)}>{T.types.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select></div>
          <Period t={t} T={T} cfg={cfg} set={set} />
          <Filters t={t} cfg={cfg} set={set} meta={meta} />
          <div><label className="label" htmlFor="rb-group">묶기</label>
            <select id="rb-group" className="input" value={cfg.group_by ?? ''} onChange={(e) => set({ group_by: e.target.value || null, chart: e.target.value ? 'bar' : 'none' })}>
              <option value="">묶지 않음</option>{t.fields.filter((f) => f.groupable).map((f) => <option key={f.key} value={f.key}>{f.label}{f.kind.startsWith('date') ? ' (월별)' : ''}</option>)}
            </select>
            {cfg.group_by && <label className="mt-1.5 flex items-center gap-1.5 text-[12.5px]"><input type="checkbox" checked={cfg.chart === 'bar'} onChange={(e) => set({ chart: e.target.checked ? 'bar' : 'none' })} />막대 차트</label>}
          </div>
          <div><label className="label" htmlFor="rb-sort">정렬</label>
            <div className="flex gap-2">
              <select id="rb-sort" className="input" value={cfg.sort.field} onChange={(e) => set({ sort: { ...cfg.sort, field: e.target.value } })}>{t.fields.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</select>
              <select className="input w-[110px]" aria-label="정렬 방향" value={cfg.sort.dir} onChange={(e) => set({ sort: { ...cfg.sort, dir: e.target.value } })}><option value="asc">오름차순</option><option value="desc">내림차순</option></select>
            </div>
          </div>
          <Columns t={t} cfg={cfg} set={set} />
        </div>
        <div className="space-y-3">
          {error && <p className="text-sm text-red-600">{error}</p>}
          {r && <Result r={r} busy={busy} />}
        </div>
      </div>
      {saving && <SaveModal rep={saving === 'update' ? rep : null} name={rep && saving === 'new' ? `${rep.name} 사본` : rep?.name ?? ''} type={type} cfg={cfg} onClose={() => setSaving(null)}
        onSaved={(x) => { setSaving(null); loadSaved(); setRep(x); navigate(`/sales/report-builder/${x.id}`) }} />}
    </>
  )
}

function Period({ t, T, cfg, set }) {
  const p = cfg.period
  const up = (x) => set({ period: { ...p, ...x } })
  return (
    <div><span className="label">기간</span>
      <div className="flex gap-2">
        <select className="input" aria-label="기간 기준" value={p.field} onChange={(e) => up({ field: e.target.value })}>{t.fields.filter((f) => f.kind.startsWith('date')).map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</select>
        <select className="input" aria-label="기간" value={p.key} onChange={(e) => up({ key: e.target.value })}>{Object.entries(T.periods).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      {p.key === 'custom' && <div className="mt-2 flex items-center gap-1"><input className="input" type="date" aria-label="시작일" value={p.from} onChange={(e) => up({ from: e.target.value })} />~<input className="input" type="date" aria-label="끝일" value={p.to} onChange={(e) => up({ to: e.target.value })} /></div>}
    </div>
  )
}

function Filters({ t, cfg, set, meta }) {
  const fs = cfg.filters
  const up = (i, x) => set({ filters: fs.map((f, j) => (j === i ? { ...f, ...x } : f)) })
  const blank = (key) => { const f = t.fields.find((x) => x.key === key); return { field: key, op: Object.keys(f.ops)[0], value: '' } }
  return (
    <div><span className="label">조건 (모두 맞는 것)</span>
      <div className="space-y-2">
        {fs.map((f, i) => {
          const d = t.fields.find((x) => x.key === f.field)
          if (!d) return null
          const v = { className: 'input', 'aria-label': '값', value: f.value, onChange: (e) => up(i, { value: e.target.value }) }
          return (
            <div key={i} className="rounded border p-2" style={{ borderColor: 'var(--border)' }}>
              <div className="flex gap-1.5">
                <select className="input" aria-label="필드" value={f.field} onChange={(e) => up(i, blank(e.target.value))}>{t.fields.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</select>
                <select className="input" aria-label="비교" value={f.op} onChange={(e) => up(i, { op: e.target.value })}>{Object.entries(d.ops).map(([k, x]) => <option key={k} value={k}>{x}</option>)}</select>
                <button type="button" aria-label="조건 지우기" className="px-1 text-slate-400 hover:text-red-600" onClick={() => set({ filters: fs.filter((_, j) => j !== i) })}>✕</button>
              </div>
              {!NO_VALUE.has(f.op) && <div className="mt-1.5">
                {d.kind === 'enum' ? <select {...v}><option value="">고르세요</option>{Object.entries(d.options).map(([k, x]) => <option key={k} value={k}>{x}</option>)}</select>
                  : d.kind === 'user' ? <select {...v}><option value="">고르세요</option><option value="__me__">나</option>{(meta?.owners ?? []).map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
                    : <input {...v} type={d.kind.startsWith('date') ? 'date' : ['number', 'money'].includes(d.kind) ? 'number' : 'text'} step="any" />}
              </div>}
            </div>
          )
        })}
        <button type="button" className="btn-secondary w-full" disabled={fs.length >= 10} onClick={() => set({ filters: [...fs, blank(t.fields[0].key)] })}>+ 조건</button>
      </div>
    </div>
  )
}

function Columns({ t, cfg, set }) {
  const cs = cfg.columns
  const label = (k) => t.fields.find((f) => f.key === k)?.label
  const move = (i, n) => { const a = [...cs]; [a[i], a[i + n]] = [a[i + n], a[i]]; set({ columns: a }) }
  const rest = t.fields.filter((f) => !cs.includes(f.key))
  return (
    <div><span className="label">열</span>
      <ul className="divide-y rounded border text-[13px]" style={{ borderColor: 'var(--border)' }}>
        {cs.map((k, i) => (
          <li key={k} className="flex items-center gap-1 px-2 py-1">{label(k)}
            <span className="ml-auto flex text-slate-500">
              <button type="button" aria-label={`${label(k)} 위로`} className="px-1 disabled:opacity-30" disabled={!i} onClick={() => move(i, -1)}>↑</button>
              <button type="button" aria-label={`${label(k)} 아래로`} className="px-1 disabled:opacity-30" disabled={i === cs.length - 1} onClick={() => move(i, 1)}>↓</button>
              <button type="button" aria-label={`${label(k)} 빼기`} className="px-1 hover:text-red-600 disabled:opacity-30" disabled={cs.length === 1} onClick={() => set({ columns: cs.filter((x) => x !== k) })}>✕</button></span></li>
        ))}
      </ul>
      {rest.length > 0 && <select className="input mt-1.5" aria-label="열 추가" value="" onChange={(e) => set({ columns: [...cs, e.target.value] })}><option value="">+ 열 추가</option>{rest.map((f) => <option key={f.key} value={f.key}>{f.label}</option>)}</select>}
    </div>
  )
}

function Result({ r, busy }) {
  const navigate = useNavigate()
  const pg = usePaged(r.rows, 20)
  const [by, setBy] = useState('count')
  const curs = Object.keys(r.amount)
  const measure = curs.includes(by) ? by : 'count'
  return (
    <div className="space-y-3" style={{ opacity: busy ? 0.6 : 1 }}>
      <div className="card flex flex-wrap items-baseline gap-x-6 gap-y-1 px-4 py-3">
        <span className="text-[13px]">{r.type_label} <b className="text-[18px]">{r.total.toLocaleString()}</b>건</span>
        {curs.length > 0 && <span className="text-[13px]">금액 <b>{moneys(r.amount)}</b>{curs.length > 1 && <span className="text-slate-500"> (통화별, 환산 안 함)</span>}</span>}
        {(r.date_from || r.date_to) && <span className="ml-auto text-[12.5px] text-slate-500">{fmtDate(r.date_from)} ~ {fmtDate(r.date_to)}</span>}
      </div>
      {r.groups.length > 0 && (
        <Section title="묶음" count={r.groups.length} action={r.config.chart === 'bar' && curs.length > 0 && (
          <select className="input !py-1 text-[12.5px]" aria-label="막대 기준" value={measure} onChange={(e) => setBy(e.target.value)}><option value="count">막대: 건수</option>{curs.map((c) => <option key={c} value={c}>막대: {c} 금액</option>)}</select>)}>
          {r.config.chart === 'bar' && <div className="px-4 py-3"><Bars groups={r.groups} by={measure} /></div>}
          <div className="max-h-[320px] overflow-auto"><table className="table"><thead><tr><th>묶음</th><th className="text-right">건수</th>{curs.length > 0 && <th className="text-right">금액</th>}</tr></thead>
            <tbody>{r.groups.map((g) => <tr key={g.label}><td>{g.label}</td><td className="text-right">{g.count.toLocaleString()}</td>{curs.length > 0 && <td className="text-right">{moneys(g.amount)}</td>}</tr>)}</tbody></table></div>
        </Section>
      )}
      <div className="card p-0">
        {r.truncated && <p className="border-b px-4 py-2 text-[12.5px] text-amber-800" style={{ borderColor: 'var(--border)' }}>표는 앞의 {r.rows.length.toLocaleString()}건만 보여 줍니다. 합계·묶음은 전체 기준입니다.</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr>{r.columns.map((c) => <th key={c.key} className={['money', 'number'].includes(c.kind) ? 'text-right' : ''}>{c.label}</th>)}</tr></thead>
            <tbody>
              {pg.rows.map((x) => (
                <tr key={x.id} className="cursor-pointer" onClick={() => navigate(x.link)}>
                  {x.cells.map((v, i) => <td key={i} className={['money', 'number'].includes(r.columns[i].kind) ? 'whitespace-nowrap text-right' : r.columns[i].kind === 'date' ? 'whitespace-nowrap' : i ? '' : 'font-semibold'}>
                    {i ? cellText(r.columns[i], v, x.currency) : <Link className="text-blue-700 hover:underline" to={x.link} onClick={(e) => e.stopPropagation()}>{cellText(r.columns[i], v, x.currency) || '(빈 값)'}</Link>}</td>)}
                </tr>
              ))}
              {!r.rows.length && <tr><td colSpan={r.columns.length}><Empty>조건에 맞는 자료가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} excel={`${r.type_label} 보고서`} /></div>
      </div>
    </div>
  )
}

function SaveModal({ rep, name: init, type, cfg, onClose, onSaved }) {
  const [f, setF] = useState({ name: init, is_shared: rep?.is_shared ?? false, on_home: rep?.on_home ?? false })
  const [error, setError] = useState('')
  const chart = cfg.chart === 'bar' && cfg.group_by
  const save = async (e) => {
    e.preventDefault()
    try {
      onSaved(await api(rep ? `/sales/report-builder/saved/${rep.id}` : '/sales/report-builder/saved', { method: rep ? 'PUT' : 'POST', body: { ...f, on_home: f.on_home && !!chart, report_type: type, config: cfg } }))
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={rep ? '보고서 저장' : '새 이름으로 저장'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <div><label className="label">이름 *</label><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus /></div>
        <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={f.is_shared} onChange={(e) => setF({ ...f, is_shared: e.target.checked })} />다른 영업 담당자도 볼 수 있게 공유 <Badge cls="bg-slate-100 text-slate-600">고치기는 나만</Badge></label>
        <label className={`flex items-center gap-2 text-[13px] ${chart ? '' : 'text-slate-400'}`}><input type="checkbox" disabled={!chart} checked={f.on_home && !!chart} onChange={(e) => setF({ ...f, on_home: e.target.checked })} />내 홈 화면에 차트로 올리기 (4개까지){!chart && ' — 묶기와 막대 차트를 고르면 쓸 수 있습니다'}</label>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={!f.name.trim()}>저장</button></div>
      </form>
    </Modal>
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
        <Section key={r.id} type="forecast" title={r.name} count={r.total} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to={`/sales/report-builder/${r.id}`}>열기 →</Link>}>
          <div className="px-4 py-3">{r.groups.length ? <Bars groups={r.groups} limit={8} /> : <Empty>자료가 없습니다.</Empty>}</div>
        </Section>
      ))}
    </div>
  )
}
