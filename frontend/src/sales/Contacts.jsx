import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import ActivityPanel from './Activities'
import { OppForm } from './Opportunities'
import {
  Empty, Field, ListHeader, OwnerSelect, OwnerOptions, RecordHeader, Section, StageBadge, Tel, fmtDate, money, urlQ, useAccountOptions, useMeta, useOwnerFilter,
} from './common'

export function ContactList() {
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [owner, setOwner] = useOwnerFilter('contacts')
  const [q, setQ] = useState(urlQ)
  const [inactive, setInactive] = useState(false)
  const [rows, setRows] = useState([])
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const pg = usePaged(rows, 20, 'sales-contacts')
  const load = () => api('/sales/contacts', { params: { q, owner_id: owner, include_inactive: inactive } }).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [owner, inactive])

  return (
    <>
      <ListHeader type="contact" title={owner ? '담당 연락처' : '전체 연락처'}>
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 연락처</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}
          onSubmit={(e) => { e.preventDefault(); load() }}>
          <span className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{rows.length}건</span>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-1 text-[12.5px]"><input type="checkbox" checked={inactive} onChange={(e) => setInactive(e.target.checked)} />사용중지 포함</label>
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
            <input className="input w-[240px]" placeholder="이름·거래처·전화·이메일 검색 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>이름</th><th>거래처</th><th>직책</th><th>부서</th><th>전화</th><th>휴대폰</th><th>이메일</th><th>담당 영업</th></tr></thead>
            <tbody>
              {pg.rows.map((x) => (
                <tr key={x.id} className={`cursor-pointer ${x.is_active ? '' : 'text-slate-400'}`} onClick={() => navigate(`/sales/contacts/${x.id}`)}>
                  <td className="font-semibold text-blue-700">{x.name}{x.is_primary && <span className="ml-1 whitespace-nowrap rounded bg-blue-50 px-1 text-[11px] font-normal text-blue-700">주 담당</span>}</td>
                  <td>{x.customer_name}</td><td>{x.title}</td><td>{x.department}</td><td><Tel n={x.phone} /></td><td><Tel n={x.mobile} /></td><td>{x.email}</td><td>{x.owner_name}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={8}><Empty>연락처가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
      {creating && <ContactForm meta={meta} onClose={() => setCreating(false)} onSaved={(x) => navigate(`/sales/contacts/${x.id}`)} />}
    </>
  )
}

const EMPTY = { customer_id: '', name: '', title: '', department: '', phone: '', mobile: '', email: '', is_primary: false, note: '', owner_id: '' }

// 연락처 등록·수정. contact 를 주면 수정, initial 로 거래처를 미리 고를 수 있음
export function ContactForm({ meta, contact, initial, onClose, onSaved }) {
  const { user } = useAuth()
  const accounts = useAccountOptions()
  const [f, setF] = useState(() => {
    const base = contact ?? { ...EMPTY, owner_id: user.role === 'sales' ? user.id : '', ...initial }
    return Object.fromEntries(Object.keys(EMPTY).map((k) => [k, base[k] ?? EMPTY[k]]))
  })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const body = { ...f, customer_id: Number(f.customer_id), owner_id: f.owner_id ? Number(f.owner_id) : null }
      const r = contact
        ? await api(`/sales/contacts/${contact.id}`, { method: 'PUT', body })
        : await api('/sales/contacts', { method: 'POST', body })
      onSaved(r)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title={contact ? `연락처 수정 — ${contact.name}` : '새 연락처'} onClose={onClose}>
      <form onSubmit={save} className="grid grid-cols-2 gap-3">
        <div className="col-span-2"><label className="label">거래처 *</label>
          <select className="input" value={f.customer_id} onChange={set('customer_id')} disabled={!!initial?.customer_id}>
            <option value="">거래처 선택</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </div>
        <div><label className="label">이름 *</label><input className="input" value={f.name} onChange={set('name')} autoFocus /></div>
        <div><label className="label">직책</label><input className="input" value={f.title} onChange={set('title')} placeholder="예: 구매팀장" /></div>
        <div><label className="label">부서</label><input className="input" value={f.department} onChange={set('department')} /></div>
        <div><label className="label">이메일</label><input className="input" value={f.email} onChange={set('email')} /></div>
        <div><label className="label">전화</label><input className="input" value={f.phone} onChange={set('phone')} /></div>
        <div><label className="label">휴대폰</label><input className="input" value={f.mobile} onChange={set('mobile')} /></div>
        <div><label className="label">담당 영업</label>
          <select className="input" value={f.owner_id ?? ''} onChange={set('owner_id')}>
            <option value="">(없음)</option>
            <OwnerOptions meta={meta} value={f.owner_id} />
          </select>
        </div>
        <label className="flex items-center gap-1.5 self-end pb-2 text-sm"><input type="checkbox" checked={f.is_primary} onChange={set('is_primary')} />주 담당자 (거래처마다 한 명)</label>
        <div className="col-span-2"><label className="label">메모</label><textarea className="input" rows={3} value={f.note ?? ''} onChange={set('note')} /></div>
        {error && <p className="col-span-2 text-sm text-red-600">{error}</p>}
        <div className="col-span-2 flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !f.customer_id || !f.name.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

export function ContactDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [x, setX] = useState(null)
  const [modal, setModal] = useState(null)
  const [error, setError] = useState('')
  const load = () => api(`/sales/contacts/${id}`).then(setX).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!x) return <div className="p-4 text-slate-500">불러오는 중…</div>

  const toggle = async () => {
    try {
      await api(`/sales/contacts/${x.id}/active`, { method: 'POST', body: { is_active: !x.is_active } })
      load()
    } catch (e) {
      alert(e.message)
    }
  }
  const del = async () => { if (await confirmDelete(`연락처 '${x.name}'`, `/sales/contacts/${x.id}`)) navigate('/sales/contacts') }

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/contacts">연락처</Link> ›</div>
      <RecordHeader type="contact" title={x.name} sub={x.is_active ? (x.is_primary ? '주 담당자' : null) : '사용중지'}
        fields={[
          { label: '거래처', value: <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${x.customer_id}`}>{x.customer_name}</Link> },
          { label: '직책', value: x.title },
          { label: '전화', value: <Tel n={x.phone} /> },
          { label: '휴대폰', value: <Tel n={x.mobile} /> },
          { label: '이메일', value: x.email && <a className="text-blue-700 hover:underline" href={`mailto:${x.email}`}>{x.email}</a> },
        ]}>
        {can('sales.write') && (
          <>
            <button className="btn-secondary" onClick={() => setModal('opp')}>새 영업기회</button>
            <button className="btn-secondary" onClick={toggle}>{x.is_active ? '사용중지' : '다시 사용'}</button>
            <button className="btn-secondary" onClick={del}>삭제</button>
            <button className="btn-primary" onClick={() => setModal('edit')}>수정</button>
          </>
        )}
      </RecordHeader>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="space-y-3">
          <div className="card">
            <h3 className="mb-3 text-[14px] font-bold">상세</h3>
            <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
              <Field label="이름">{x.name}</Field>
              <Field label="거래처">{x.customer_name}</Field>
              <Field label="직책">{x.title}</Field>
              <Field label="부서">{x.department}</Field>
              <Field label="전화"><Tel n={x.phone} /></Field>
              <Field label="휴대폰"><Tel n={x.mobile} /></Field>
              <Field label="이메일">{x.email}</Field>
              <Field label="담당 영업">{x.owner_name}</Field>
              <Field label="메모" wide>{x.note}</Field>
            </div>
          </div>
          <Section type="opportunity" title="영업기회" count={x.opportunities.length}>
            {x.opportunities.length ? (
              <table className="table">
                <thead><tr><th>영업기회명</th><th>단계</th><th className="text-right">금액</th><th>마감일</th></tr></thead>
                <tbody>
                  {x.opportunities.map((o) => (
                    <tr key={o.id} className="cursor-pointer" onClick={() => navigate(`/sales/opportunities/${o.id}`)}>
                      <td className="font-semibold text-blue-700">{o.name}</td><td><StageBadge o={o} /></td>
                      <td className="text-right">{money(o.amount, o.currency)}</td><td className="whitespace-nowrap">{fmtDate(o.close_date)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : <Empty>이 연락처와 연결된 영업기회가 없습니다.</Empty>}
          </Section>
        </div>
        <ActivityPanel link={{ contact_id: x.id }} mail={{ pick: { customer_id: x.customer_id }, to: [x.email] }} />
      </div>
      {modal === 'edit' && <ContactForm meta={meta} contact={x} onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
      {modal === 'opp' && <OppForm meta={meta} initial={{ customer_id: x.customer_id, contact_id: x.id }} onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
    </>
  )
}
