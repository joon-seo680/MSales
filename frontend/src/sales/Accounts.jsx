import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, CURRENCIES } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import { fmtDateSf, kstDate, timeMs } from '../time'
import ActivityPanel from './Activities'
import { QuoteSection } from './Quotes'
import { CaseSection } from './Cases'
import { DormantList } from './Insight'
import { FileSection } from './Files'
import { PostPanel } from './Chatter'
import { ContactForm } from './Contacts'
import { OppForm } from './Opportunities'
import ListView, { When } from './ListView'
import { COLUMNS, haystack, ownerFull } from './accountColumns'
import {
  Empty, Field, OrderBadge, OwnerSelect, OwnerOptions, RecordHeader, Section, StageBadge, Tabs, Tel, fmtDate, money, moneys, addDays, useMeta, useOwnerFilter,
} from './common'

// 거래처 = M.MFG 고객. 영업은 새 거래처 등록과 영업정보(담당·유형·등급·업종 등)만 고친다

const customerOf = (foreign) => (rows) => rows.filter((r) => r.record_type === '고객' && r.is_foreign === foreign)
const ALL = { view: 'all' }
const G = '목록 보기'
const VIEWS = [
  { key: 'all', label: '모든 계정', group: G, params: ALL },
  { key: 'recent', label: '최근 조회 항목', group: G, params: { view: 'recent' }, sort: null, sortLabel: '최근 조회 순', empty: '아직 열어 본 계정이 없습니다. 계정을 열면 여기에 최근 순으로 쌓입니다.' },
  { key: 'mine', label: '내 계정', group: G, params: ALL, prep: (rows, me) => rows.filter((r) => r.owner_id === me.id), filter: '내 계정', empty: '내가 담당하는 계정이 없습니다.' },
  { key: 'foreign', label: '해외 고객', group: G, params: ALL, prep: customerOf(true), filter: '국가, 계정 레코드 유형' },
  { key: 'domestic', label: '국내 고객', group: G, params: ALL, prep: customerOf(false), filter: '국가, 계정 레코드 유형' },
  { key: 'competitor', label: '경쟁사', group: G, params: ALL, prep: (rows) => rows.filter((r) => r.record_type === '경쟁사'), filter: '계정 레코드 유형' },
  { key: 'new', label: '신규 등록 계정', group: G, params: ALL, sort: null, sortLabel: '최근 등록 순', filter: '최근 30일 등록', empty: '최근 30일 안에 등록한 계정이 없습니다.',
    prep: (rows) => rows.filter((r) => kstDate(r.created_at) >= addDays(-30)).sort((x, y) => timeMs(y.created_at) - timeMs(x.created_at)) },
  { key: 'dormant', label: '휴면 계정', group: G, render: () => <DormantView /> },
]

// 휴면 계정: 수주 기준이라 열이 다르다
function DormantView() {
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('accounts')
  return (
    <>
      <div className="flex justify-end px-4 pt-2.5"><OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[176px]" /></div>
      <DormantList owner={owner} />
    </>
  )
}

const Owner = ({ r, c }) => <span className={r.owner_name ? '' : 'text-slate-500'} title={r.owner_name ? ownerFull(r) : r.sf_owner_name ? `${r.sf_owner_name} · Salesforce 의 원래 소유자입니다. 이 앱에는 담당자가 없습니다.` : undefined}>{c.text(r)}</span>
const ownerCell = (key) => {
  const c = COLUMNS.find((x) => x.key === key)
  return (r) => <td key={key} className="whitespace-nowrap"><Owner r={r} c={c} /></td>
}
const CELLS = {
  record_type: (r) => <td key="record_type" className="whitespace-nowrap"><Link className="text-info hover:underline" tabIndex={-1} to={`/sales/accounts/${r.id}`}>{r.record_type}</Link></td>,
  name: (r) => <td key="name" className="max-w-[240px] 2xl:max-w-[330px]"><Link className="block truncate text-info hover:underline" title={r.name} to={`/sales/accounts/${r.id}`}>{r.name}</Link></td>,
  country: (r) => <td key="country" className="max-w-[110px] 2xl:max-w-[140px] truncate" title={r.country_label ?? undefined}>{r.country_label}</td>,
  owner_alias: ownerCell('owner_alias'),
  updated_at: (r) => <td key="updated_at"><When v={r.updated_at} /></td>,
  division: (r) => <td key="division" className="whitespace-nowrap">{r.division}</td>,
  last_activity: (r) => <td key="last_activity" className="whitespace-nowrap">{fmtDateSf(r.last_activity)}</td>,
  owner: ownerCell('owner'),
  employees: (r) => <td key="employees" className="text-right">{r.employees?.toLocaleString()}</td>,
}

export function AccountList() {
  const { can } = useAuth()
  const meta = useMeta()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const [sp] = useSearchParams()
  return (
    <>
      <ListView name="sales-accounts" type="account" url="/sales/accounts" views={VIEWS} columns={COLUMNS} cells={CELLS} haystack={haystack} numbered
        startView={sp.get('view') === 'dormant' ? 'dormant' : null} defaultSort={{ key: 'record_type', dir: 'asc' }}
        searchHint="모든 열과 소유자 전체 이름·사업자번호·전화·이메일·업종" empty="계정이 없습니다.">
        {can('sales.write') && <button className="btn-primary" onClick={() => setCreating(true)}>새 계정</button>}
      </ListView>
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
    <Modal title="새 계정" onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <div>
          <div className="mb-2 text-[13px] font-bold">기본 정보 <span className="font-normal" style={{ color: 'var(--text-faint)' }}>— M.MFG 고객에도 같이 등록됩니다</span></div>
          <div className="grid grid-cols-2 gap-3">
            <div className="col-span-2"><label className="label">계정명 *</label><input className="input" value={c.name} onChange={setc('name')} autoFocus /></div>
            <label className="col-span-2 flex items-center gap-1.5 text-sm"><input type="checkbox" checked={c.is_foreign} onChange={setc('is_foreign')} />해외 계정</label>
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
  useEffect(() => {
    load()
    api(`/sales/accounts/${id}/viewed`, { method: 'POST' }).catch(() => {}) // 최근 조회 항목. 실패해도 상세는 보여 준다
  }, [id])
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!a) return <div className="p-4 text-slate-500">불러오는 중…</div>
  const c = a.customer

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/accounts">계정</Link> ›</div>
      <RecordHeader type="account" title={a.name} sub={a.is_active ? null : '사용중지'}
        fields={[
          { label: '계정 레코드 유형', value: a.record_type },
          { label: '국가', value: a.country_label },
          { label: '사업부', value: a.division },
          { label: '소유자', value: ownerFull(a) },
          { label: '전화', value: <Tel n={a.phone} /> },
          { label: '마지막 활동', value: fmtDateSf(a.last_activity) },
          { label: '진행 중 기회', value: a.open_count ? `${a.open_count}건 · ${moneys(a.open_amount)}` : '없음' },
        ]}>
        {can('sales.write') && (
          <>
            <button className="btn-secondary" onClick={() => setModal('contact')}>새 연락처</button>
            <button className="btn-secondary" onClick={() => setModal('opp')}>새 기회</button>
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
              <Section type="opportunity" title="기회" count={a.opportunities.length}
                action={can('sales.write') && <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setModal('opp')}>새로 만들기</button>}>
                {a.opportunities.length ? (
                  <table className="table">
                    <thead><tr><th>기회명</th><th>단계</th><th className="text-right">금액</th><th>마감일</th><th>담당</th></tr></thead>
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
                ) : <Empty>기회가 없습니다.</Empty>}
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
                  <Field label="계정명">{c.name}</Field>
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
                  <Field label="담당 영업">{a.owner_name ?? (a.sf_owner_name && `없음 (Salesforce 소유자 ${a.sf_owner_name})`)}</Field>
                  <Field label="거래 구분">{meta?.account_types?.[a.account_type]}</Field>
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
