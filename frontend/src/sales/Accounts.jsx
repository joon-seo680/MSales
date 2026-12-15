import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, CURRENCIES } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import ActivityPanel from './Activities'
import { QuoteSection } from './Quotes'
import { CaseSection } from './Cases'
import { DormantList } from './Insight'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { ContactForm } from './Contacts'
import { OppForm } from './Opportunities'
import {
  Empty, Field, ListHeader, OrderBadge, OwnerSelect, OwnerOptions, Pills, RecordHeader, Section, StageBadge, Tabs, Tel, fmtDate, money, moneys, addDays, urlQ, useMeta, useOwnerFilter,
} from './common'

// 거래처 = M.MFG 고객. 영업은 새 거래처 등록과 영업정보(담당·유형·등급·업종 등)만 고친다

export function AccountList() {
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [owner, setOwner] = useOwnerFilter('accounts')
  const [q, setQ] = useState(urlQ)
  const [type, setType] = useState('')
  const [region, setRegion] = useState('')
  const [rating, setRating] = useState('')
  const [rows, setRows] = useState([])
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [sp, setSp] = useSearchParams()
  const dormant = sp.get('view') === 'dormant'
  const recent = addDays(-30)
  const shown = rows.filter((a) => (region === 'foreign' ? a.is_foreign : region === 'domestic' ? !a.is_foreign : region === 'recent' ? fmtDate(a.created_at) >= recent : true))
  const pg = usePaged(shown, 20, 'sales-accounts')
  const load = () => api('/sales/accounts', { params: { q, owner_id: owner, account_type: type, rating } }).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [owner, type, rating])

  return (
    <>
      <ListHeader type="account" title={owner ? '담당 거래처' : '전체 거래처'}>
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 거래처</button>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}
          onSubmit={(e) => { e.preventDefault(); load() }}>
          <Pills tabs={[['', '전체'], ['domestic', '국내'], ['foreign', '해외'], ['recent', '최근 30일 등록'], ['dormant', '휴면 거래처']]}
            value={dormant ? 'dormant' : region} onChange={(k) => { if (k !== 'dormant') setRegion(k); setSp(k === 'dormant' ? { view: k } : {}) }} />
          {!dormant && <span className="text-[12.5px]" style={{ color: 'var(--text-muted)' }}>{shown.length}건</span>}
          <div className="ml-auto flex flex-wrap gap-2">
            <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />
            {!dormant && <>
            <select className="input w-[110px]" value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">모든 유형</option>
              {Object.entries(meta?.account_types ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className="input w-[100px]" value={rating} onChange={(e) => setRating(e.target.value)}>
              <option value="">모든 등급</option>
              {Object.entries(meta?.ratings ?? {}).map(([k, v]) => <option key={k} value={k}>등급 {v}</option>)}
            </select>
            <input className="input w-[220px]" placeholder="이름·사업자번호·업종 검색 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
            </>}
          </div>
        </form>
        {dormant ? <DormantList owner={owner} /> : <>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead>
              <tr><th>거래처명</th><th>유형</th><th>등급</th><th>업종</th><th>전화</th><th>담당 영업</th><th className="text-right">진행 중 영업기회</th></tr>
            </thead>
            <tbody>
              {pg.rows.map((a) => (
                <tr key={a.id} className="cursor-pointer" onClick={() => navigate(`/sales/accounts/${a.id}`)}>
                  <td className="font-semibold text-blue-700">{a.name}{a.is_foreign && <span className="ml-1 text-[11px] font-normal text-slate-400">해외</span>}</td>
                  <td>{meta?.account_types?.[a.account_type] ?? ''}</td>
                  <td>{meta?.ratings?.[a.rating] ?? ''}</td>
                  <td>{a.industry}</td>
                  <td>{a.phone}</td>
                  <td>{a.owner_name}</td>
                  <td className="text-right">{a.open_count ? `${a.open_count}건 · ${moneys(a.open_amount)}` : ''}</td>
                </tr>
              ))}
              {!shown.length && <tr><td colSpan={7}><Empty>거래처가 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
        </>}
      </div>
      {creating && <AccountForm meta={meta} onClose={() => setCreating(false)} onSaved={(id) => navigate(`/sales/accounts/${id}`)} />}
    </>
  )
}

const EMPTY_CUSTOMER = { name: '', is_foreign: false, biz_no: '', ceo: '', phone: '', email: '', address: '', country: '', currency: 'KRW' }

// 새 거래처 (고객 기본정보 + 영업정보)
export function AccountForm({ meta, onClose, onSaved }) {
  const { user } = useAuth()
  const [c, setC] = useState(EMPTY_CUSTOMER)
  const [p, setP] = useState({ account_type: 'prospect', rating: '', industry: '', website: '', owner_id: user.role === 'sales' ? user.id : '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const setc = (k) => (e) => setC({ ...c, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const setp = (k) => (e) => setP({ ...p, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const profile = { ...p, owner_id: p.owner_id ? Number(p.owner_id) : null, account_type: p.account_type || null, rating: p.rating || null }
      const r = await api('/sales/accounts', { method: 'POST', body: { customer: { ...c, currency: c.is_foreign ? c.currency : 'KRW' }, profile } })
      onSaved(r.id)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="새 거래처" onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <div>
          <div className="mb-2 text-[13px] font-bold">기본 정보 <span className="font-normal" style={{ color: 'var(--text-faint)' }}>— M.MFG 고객에도 같이 등록됩니다</span></div>
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2"><label className="label">거래처명 *</label><input className="input" value={c.name} onChange={setc('name')} autoFocus /></div>
            <label className="col-span-2 flex items-center gap-1.5 text-sm"><input type="checkbox" checked={c.is_foreign} onChange={setc('is_foreign')} />해외 거래처</label>
            {c.is_foreign ? (
              <>
                <div><label className="label">국가</label><input className="input" value={c.country} onChange={setc('country')} /></div>
                <div><label className="label">통화</label>
                  <select className="input" value={c.currency} onChange={setc('currency')}>{CURRENCIES.filter((x) => x !== 'KRW').map((x) => <option key={x}>{x}</option>)}</select>
                </div>
              </>
            ) : (
              <>
                <div><label className="label">사업자번호</label><input className="input" value={c.biz_no} onChange={setc('biz_no')} placeholder="000-00-00000" /></div>
                <div><label className="label">대표자</label><input className="input" value={c.ceo} onChange={setc('ceo')} /></div>
              </>
            )}
            <div><label className="label">대표 전화</label><input className="input" value={c.phone} onChange={setc('phone')} /></div>
            <div><label className="label">대표 이메일</label><input className="input" value={c.email} onChange={setc('email')} /></div>
            <div className="col-span-2"><label className="label">주소</label><input className="input" value={c.address} onChange={setc('address')} /></div>
          </div>
        </div>
        <ProfileFields p={p} setp={setp} meta={meta} />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !c.name.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

function ProfileFields({ p, setp, meta, full }) {
  return (
    <div>
      <div className="mb-2 text-[13px] font-bold">영업 정보</div>
      <div className="grid grid-cols-2 gap-3">
        <div><label className="label">담당 영업</label>
          <select className="input" value={p.owner_id ?? ''} onChange={setp('owner_id')}>
            <option value="">(없음)</option>
            <OwnerOptions meta={meta} value={p.owner_id} />
          </select>
        </div>
        <div><label className="label">유형</label>
          <select className="input" value={p.account_type ?? ''} onChange={setp('account_type')}>
            <option value="">(없음)</option>
            {Object.entries(meta?.account_types ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div><label className="label">등급</label>
          <select className="input" value={p.rating ?? ''} onChange={setp('rating')}>
            <option value="">(없음)</option>
            {Object.entries(meta?.ratings ?? {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        <div><label className="label">업종</label><input className="input" value={p.industry ?? ''} onChange={setp('industry')} /></div>
        <div className={full ? '' : 'col-span-2'}><label className="label">웹사이트</label><input className="input" value={p.website ?? ''} onChange={setp('website')} /></div>
        {full && (
          <>
            <div><label className="label">직원 수</label><input className="input" type="number" min="0" value={p.employees ?? ''} onChange={setp('employees')} /></div>
            <div><label className="label">연매출 (원)</label><input className="input" type="number" min="0" value={p.annual_revenue ?? ''} onChange={setp('annual_revenue')} /></div>
            <div><label className="label">결제 기일 (선적 후 일수)</label><input className="input" type="number" min="0" max="365" placeholder="비우면 결제조건·기본값" value={p.payment_days ?? ''} onChange={setp('payment_days')} /></div>
            <div className="col-span-2"><label className="label">설명</label><textarea className="input" rows={3} value={p.description ?? ''} onChange={setp('description')} /></div>
          </>
        )}
      </div>
    </div>
  )
}

function ProfileForm({ account, meta, onClose, onSaved }) {
  const [p, setP] = useState({ ...account })
  const [error, setError] = useState('')
  const setp = (k) => (e) => setP({ ...p, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    try {
      const n = (v) => (v === '' || v === null || v === undefined ? null : Number(v))
      await api(`/sales/accounts/${account.id}/profile`, {
        method: 'PUT',
        body: {
          owner_id: n(p.owner_id), account_type: p.account_type || null, rating: p.rating || null, industry: p.industry,
          website: p.website, employees: n(p.employees), annual_revenue: n(p.annual_revenue), description: p.description,
          payment_days: n(p.payment_days),
        },
      })
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={`영업 정보 수정 — ${account.name}`} onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <ProfileFields p={p} setp={setp} meta={meta} full />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary">저장</button>
        </div>
      </form>
    </Modal>
  )
}

export function AccountDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [a, setA] = useState(null)
  const [tab, setTab] = useState('related')
  const [modal, setModal] = useState(null) // 'profile' | 'contact' | 'opp'
  const [error, setError] = useState('')
  const load = () => api(`/sales/accounts/${id}`).then(setA).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!a) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const c = a.customer

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/accounts">거래처</Link> ›</div>
      <RecordHeader type="account" title={a.name} sub={a.is_active ? null : '사용중지'}
        fields={[
          { label: '유형', value: meta?.account_types?.[a.account_type] },
          { label: '등급', value: meta?.ratings?.[a.rating] },
          { label: '담당 영업', value: a.owner_name },
          { label: '전화', value: <Tel n={a.phone} /> },
          { label: '업종', value: a.industry },
          { label: '진행 중 영업기회', value: a.open_count ? `${a.open_count}건 · ${moneys(a.open_amount)}` : '없음' },
        ]}>
        {can('sales.write') && (
          <>
            <button className="btn-secondary" onClick={() => setModal('contact')}>새 연락처</button>
            <button className="btn-secondary" onClick={() => setModal('opp')}>새 영업기회</button>
            <button className="btn-primary" onClick={() => setModal('profile')}>영업 정보 수정</button>
          </>
        )}
      </RecordHeader>

      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_400px]">
        <div className="card p-0">
          <Tabs tabs={[['related', '관련 항목'], ['detail', '상세']]} value={tab} onChange={setTab} />
          {tab === 'related' ? (
            <div className="space-y-3 p-3">
              <Section type="contact" title="연락처" count={a.contacts.length}
                action={can('sales.write') && <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setModal('contact')}>새로 만들기</button>}>
                {a.contacts.length ? (
                  <table className="table">
                    <thead><tr><th>이름</th><th>직책</th><th>전화</th><th>휴대폰</th><th>이메일</th></tr></thead>
                    <tbody>
                      {a.contacts.map((x) => (
                        <tr key={x.id} className={`cursor-pointer ${x.is_active ? '' : 'text-slate-400'}`} onClick={() => navigate(`/sales/contacts/${x.id}`)}>
                          <td className="font-semibold text-blue-700">{x.name}{x.is_primary && <span className="ml-1 whitespace-nowrap rounded bg-blue-50 px-1 text-[11px] font-normal text-blue-700">주 담당</span>}</td>
                          <td>{x.title}</td><td><Tel n={x.phone} /></td><td><Tel n={x.mobile} /></td><td>{x.email}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty>등록한 연락처가 없습니다.</Empty>}
              </Section>
              <Section type="opportunity" title="영업기회" count={a.opportunities.length}
                action={can('sales.write') && <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setModal('opp')}>새로 만들기</button>}>
                {a.opportunities.length ? (
                  <table className="table">
                    <thead><tr><th>영업기회명</th><th>단계</th><th className="text-right">금액</th><th>마감일</th><th>담당</th></tr></thead>
                    <tbody>
                      {a.opportunities.map((o) => (
                        <tr key={o.id} className="cursor-pointer" onClick={() => navigate(`/sales/opportunities/${o.id}`)}>
                          <td className="font-semibold text-blue-700">{o.name}</td>
                          <td><StageBadge o={o} /></td>
                          <td className="text-right">{money(o.amount, o.currency)}</td>
                          <td className="whitespace-nowrap">{fmtDate(o.close_date)}</td>
                          <td>{o.owner_name}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty>영업기회가 없습니다.</Empty>}
              </Section>
              <Section type="order" title="수주" count={a.orders.length}>
                {a.orders.length ? (
                  <table className="table">
                    <thead><tr><th>수주번호</th><th>수주일</th><th>진행</th><th className="text-right">공급가액</th><th>담당</th></tr></thead>
                    <tbody>
                      {a.orders.map((o) => (
                        <tr key={o.id} className="cursor-pointer" onClick={() => navigate(`/sales/orders/${o.id}`)}>
                          <td className="whitespace-nowrap font-mono text-xs text-blue-700">{o.order_no}</td><td className="whitespace-nowrap">{fmtDate(o.order_date)}</td>
                          <td><OrderBadge o={o} /></td><td className="text-right">{money(o.subtotal, o.currency)}</td><td>{o.owner_name}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                ) : <Empty>수주가 없습니다.</Empty>}
              </Section>
              <FileSection type="account" id={a.id} />
            </div>
          ) : (
            <div className="space-y-5 p-4">
              <div>
                <div className="mb-2 flex items-baseline gap-2">
                  <h3 className="text-[14px] font-bold">기본 정보</h3>
                  <span className="text-[12px]" style={{ color: 'var(--text-faint)' }}>수정은 M.MFG 고객 화면(구매·회계)에서</span>
                </div>
                <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
                  <Field label="거래처명">{c.name}</Field>
                  <Field label="정식 상호">{c.legal_name}</Field>
                  <Field label="구분">{c.is_foreign ? `해외 ${c.country ?? ''}` : '국내'}</Field>
                  <Field label="사업자번호">{c.biz_no}</Field>
                  <Field label="대표자">{c.ceo}</Field>
                  <Field label="업태 / 종목">{[c.biz_type, c.biz_item].filter(Boolean).join(' / ')}</Field>
                  <Field label="대표 전화"><Tel n={c.phone} /></Field>
                  <Field label="대표 이메일">{c.email}</Field>
                  <Field label="통화">{c.currency}</Field>
                  <Field label="결제조건">{c.payment_terms}</Field>
                  <Field label="주소" wide>{c.address}</Field>
                </div>
              </div>
              <div>
                <h3 className="mb-2 text-[14px] font-bold">영업 정보</h3>
                <div className="grid grid-cols-2 gap-x-4 gap-y-2 sm:gap-x-6">
                  <Field label="담당 영업">{a.owner_name}</Field>
                  <Field label="유형">{meta?.account_types?.[a.account_type]}</Field>
                  <Field label="등급">{meta?.ratings?.[a.rating]}</Field>
                  <Field label="업종">{a.industry}</Field>
                  <Field label="웹사이트">{a.website && <a className="text-blue-700 hover:underline" href={/^https?:/.test(a.website) ? a.website : `http://${a.website}`} target="_blank" rel="noreferrer">{a.website}</a>}</Field>
                  <Field label="직원 수">{a.employees != null ? `${Number(a.employees).toLocaleString()}명` : ''}</Field>
                  <Field label="연매출">{a.annual_revenue != null ? money(a.annual_revenue) : ''}</Field>
                  <Field label="결제 기일">{a.payment_days != null ? `선적 후 ${a.payment_days}일` : ''}</Field>
                  <Field label="설명" wide>{a.description}</Field>
                </div>
              </div>
            </div>
          )}
        </div>
        <div className="space-y-3">
          <QuoteSection params={{ customer_id: a.id }} newLink={`/sales/quotes/new?customer_id=${a.id}`} />
          <CaseSection params={{ customer_id: a.id }} newLink={`/sales/cases?new=1&customer_id=${a.id}`} />
          <ActivityPanel link={{ customer_id: a.id }} mail={{ pick: { customer_id: a.id } }} />
          <PostPanel type="account" id={a.id} />
        </div>
      </div>

      {modal === 'profile' && <ProfileForm account={a} meta={meta} onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
      {modal === 'contact' && <ContactForm meta={meta} initial={{ customer_id: a.id }} onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
      {modal === 'opp' && <OppForm meta={meta} initial={{ customer_id: a.id }} onClose={() => setModal(null)} onSaved={() => { setModal(null); load() }} />}
    </>
  )
}
