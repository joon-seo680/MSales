import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { Badge, Empty, Field, ListHeader, Loading, OwnerSelect, Pills, RecordHeader, fmtDate, todayStr, urlQ, useAccountOptions, useMeta, useOwnerFilter } from './common'

const STATUS = [['planning', '계획'], ['in_progress', '진행 중'], ['on_hold', '보류'], ['completed', '완료'], ['cancelled', '취소']]
const COLOR = { planning: 'bg-slate-100 text-slate-700', in_progress: 'bg-blue-100 text-blue-800', on_hold: 'bg-amber-100 text-amber-800', completed: 'bg-green-100 text-green-800', cancelled: 'bg-slate-200 text-slate-500' }
const PStatus = ({ p }) => <><Badge cls={COLOR[p.status]}>{p.status_label}</Badge>{p.delayed && <> <Badge cls="bg-red-100 text-red-700">지연</Badge></>}</>
const Progress = ({ v }) => (
  <div className="flex items-center gap-2">
    <div className="h-2 w-24 overflow-hidden rounded" style={{ background: 'var(--surface-alt)' }}><div className="h-full" style={{ width: `${v}%`, background: 'var(--info)' }} /></div>
    <span className="w-9 text-right font-mono text-[12px]">{v}%</span>
  </div>
)

export function ProjectList() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('projects')
  const [status, setStatus] = useState(() => (urlQ() ? '' : 'open'))
  const [q, setQ] = useState(urlQ)
  const [rows, setRows] = useState([])
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const pg = usePaged(rows, 20, 'sales-projects')
  const load = () => api('/sales/projects', { params: { q, status, owner_id: owner } }).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [status, owner])
  return (
    <>
      <ListHeader type="project" title="프로젝트">{can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 프로젝트</button>}</ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <Pills tabs={[['open', '끝나지 않은 것'], ['delayed', '지연'], ...STATUS, ['', '전체']]} value={status} onChange={setStatus} />
          <span className="text-[12.5px] text-slate-500">{rows.length}건</span>
          <div className="ml-auto flex flex-wrap gap-2">
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[150px]" />
            <input className="input w-[255px]" placeholder="프로젝트·계정 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>프로젝트</th><th>계정</th><th>상태</th><th>진행률</th><th>시작일</th><th>종료일</th><th>담당</th></tr></thead>
            <tbody>
              {pg.rows.map((p) => (
                <tr key={p.id} className="cursor-pointer" onClick={() => navigate(`/sales/projects/${p.id}`)}>
                  <td className="font-semibold text-blue-700">{p.name}</td><td>{p.customer_name}</td><td className="whitespace-nowrap"><PStatus p={p} /></td><td><Progress v={p.progress} /></td>
                  <td className="whitespace-nowrap">{fmtDate(p.start_date)}</td><td className={`whitespace-nowrap ${p.delayed ? 'font-semibold text-red-600' : ''}`}>{fmtDate(p.end_date)}</td><td>{p.owner_name}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={7}><Empty>프로젝트가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
      {creating && <ProjectForm meta={meta} onClose={() => setCreating(false)} onSaved={(p) => navigate(`/sales/projects/${p.id}`)} />}
    </>
  )
}

function ProjectForm({ meta, project: p, onClose, onSaved }) {
  const { user } = useAuth()
  const accounts = useAccountOptions()
  const [opps, setOpps] = useState([])
  const s = (v) => (v == null ? '' : String(v))
  const [f, setF] = useState({ name: p?.name ?? '', status: p?.status ?? 'planning', start_date: p ? s(p.start_date) : todayStr(), end_date: s(p?.end_date), progress: s(p?.progress ?? 0),
    description: p?.description ?? '', customer_id: s(p?.customer_id), opportunity_id: s(p?.opportunity_id), owner_id: p ? s(p.owner_id) : user.role === 'sales' ? String(user.id) : '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!f.customer_id) { setOpps([]); return }
    api('/sales/opportunities', { params: { customer_id: f.customer_id } }).then(setOpps).catch(() => {})
  }, [f.customer_id])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    const n = (v) => (v ? Number(v) : null)
    try {
      onSaved(await api(p ? `/sales/projects/${p.id}` : '/sales/projects', { method: p ? 'PUT' : 'POST', body: { ...f, start_date: f.start_date || null, end_date: f.end_date || null,
        progress: Number(f.progress) || 0, customer_id: n(f.customer_id), opportunity_id: n(f.opportunity_id), owner_id: n(f.owner_id) } }))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={p ? '프로젝트 수정' : '새 프로젝트'} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label">프로젝트명 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus /></div>
        <div><label className="label">상태</label><select className="input" value={f.status} onChange={set('status')}>{STATUS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
        <div><label className="label">진행률 %</label><input className="input text-right" type="number" min="0" max="100" step="1" value={f.status === 'completed' ? '100' : f.progress} disabled={f.status === 'completed'} onChange={set('progress')} /></div>
        <div><label className="label">시작일</label><input className="input" type="date" value={f.start_date} onChange={set('start_date')} /></div>
        <div><label className="label">종료일</label><input className="input" type="date" min={f.start_date || undefined} value={f.end_date} onChange={set('end_date')} /></div>
        <div><label className="label">계정</label><select className="input" value={f.customer_id} onChange={(e) => setF({ ...f, customer_id: e.target.value, opportunity_id: '' })}><option value="">-</option>{accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></div>
        <div><label className="label">기회</label><select className="input" value={f.opportunity_id} disabled={!f.customer_id} onChange={set('opportunity_id')}><option value="">-</option>{opps.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></div>
        <div><label className="label">담당</label><OwnerSelect value={f.owner_id} onChange={(v) => setF({ ...f, owner_id: v })} meta={meta} blank="(없음)" /></div>
        <div className="col-span-2"><label className="label">설명</label><textarea className="input" rows={4} value={f.description} onChange={set('description')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy || !f.name.trim()}>저장</button></div>
      </form>
    </Modal>
  )
}

export function ProjectDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  const [p, setP] = useState(null)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(false)
  useEffect(() => { api(`/sales/projects/${id}`).then(setP).catch((e) => setError(e.message)) }, [id])
  if (!p) return <Loading error={error} />
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/projects">프로젝트</Link> ›</div>
      <RecordHeader type="project" title={p.name} sub={<PStatus p={p} />} fields={[
        { label: '계정', value: p.customer_id && <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${p.customer_id}`}>{p.customer_name}</Link> },
        { label: '기간', value: `${fmtDate(p.start_date) || '미정'} ~ ${fmtDate(p.end_date) || '미정'}` }, { label: '진행률', value: <Progress v={p.progress} /> }, { label: '담당', value: p.owner_name }]}>
        {can('sales.write') && <>
          <button className="btn-secondary text-red-600" onClick={async () => { if (await confirmDelete(`프로젝트 '${p.name}'`, `/sales/projects/${id}`)) navigate('/sales/projects', { replace: true }) }}>삭제</button>
          <button className="btn-primary" onClick={() => setEditing(true)}>수정</button></>}
      </RecordHeader>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card self-start">
          <div className="grid grid-cols-2 gap-x-6 gap-y-2">
            <Field label="기회">{p.opportunity_id && <Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${p.opportunity_id}`}>{p.opportunity_name}</Link>}</Field>
            <Field label="등록일">{fmtDate(p.created_at)}</Field>
            <Field label="설명" wide>{p.description}</Field>
          </div>
        </div>
        <div className="space-y-3"><FileSection type="project" id={p.id} /><PostPanel type="project" id={p.id} /></div>
      </div>
      {editing && <ProjectForm meta={meta} project={p} onClose={() => setEditing(false)} onSaved={(x) => { setEditing(false); setP(x) }} />}
    </>
  )
}
