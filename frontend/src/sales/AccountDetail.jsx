import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, confirmDelete, CURRENCIES } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { fmtDateSf, fmtDateTimeSf, kstDate } from '../time'
import { ProfileFields } from './Accounts'
import { ownerFull } from './accountColumns'
import { PostPanel } from './Chatter'
import { ContactForm } from './Contacts'
import { size, useFiles } from './Files'
import { OppForm } from './Opportunities'
import RowMenu from './RowMenu'
import Timeline from './Timeline'
import { Empty, Field, ListHeader, Loading, OwnerOptions, RecordHeader, Section, Tabs, Tel, money, moneySf, useMeta } from './common'

// 계정 상세 (Salesforce 의 계정 화면과 같은 구성): 왼쪽 관련됨·세부 사항, 오른쪽 활동·Chatter.
// 거래처 = M.MFG 고객과 같은 행이다. 여기서 이름·주소를 고치면 고객 정보도 함께 바뀐다.

const MAX = 6 // 관련 목록 카드에 보이는 개수. 나머지는 [모두 보기]
const PROFILE = ['owner_id', 'account_type', 'rating', 'industry', 'website', 'employees', 'annual_revenue', 'description', 'payment_days']
const num = (v) => (v === '' || v == null ? null : Number(v))
const profileBody = (p) => ({
  ...Object.fromEntries(PROFILE.map((k) => [k, p[k] === '' ? null : p[k] ?? null])),
  owner_id: num(p.owner_id), employees: num(p.employees), annual_revenue: num(p.annual_revenue), payment_days: num(p.payment_days),
})
const webUrl = (v) => (/^https?:/i.test(v) ? v : `http://${v}`)
const a1 = 'text-info hover:underline'
const Mail = ({ v }) => (v ? <a className={`block truncate ${a1}`} title={v} href={`mailto:${v}`}>{v}</a> : null)
const ext = (n) => (/\.([a-z0-9]{1,5})$/i.exec(n)?.[1] ?? '').toLowerCase()

// 계정과 딸린 자료, 관련 목록의 정의. 상세 화면과 [모두 보기] 화면이 함께 쓴다
function useAccount(id) {
  const { can } = useAuth()
  const w = can('sales.write')
  const meta = useMeta()
  const navigate = useNavigate()
  const [a, setA] = useState(null)
  const [more, setMore] = useState({ quotes: [], cases: [], projects: [] })
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // { type, x }
  const files = useFiles('account', id)
  const pick = useRef(null)
  const load = () => api(`/sales/accounts/${id}`).then((r) => { setA(r); setError('') }).catch((e) => setError(e.message))
  useEffect(() => {
    let live = true
    setA(null)
    setMore({ quotes: [], cases: [], projects: [] })
    load()
    const params = { customer_id: id }
    const put = (k) => (r) => live && setMore((m) => ({ ...m, [k]: r }))
    api('/sales/quotes', { params }).then(put('quotes')).catch(() => {})
    api('/sales/projects', { params }).then(put('projects')).catch(() => {})
    Promise.all(['open', 'closed'].map((status) => api('/sales/cases', { params: { ...params, status } }))).then((r) => put('cases')(r.flat())).catch(() => {})
    return () => { live = false }
  }, [id])

  const saved = () => { setModal(null); load() }
  const remove = (label, path) => async () => { if (await confirmDelete(label, path)) load() }
  const editOpp = async (o) => { try { setModal({ type: 'opp', x: await api(`/sales/opportunities/${o.id}`) }) } catch (e) { alert(e.message) } }
  const fileRows = [...files.rows, ...(a?.sf_files ?? [])]

  // name·href(또는 open): 파란 제목, lines: 카드에 보일 항목 [이름, 값], cols: [모두 보기] 표에만 더 나오는 항목
  const lists = !a ? [] : [
    { key: 'opportunities', type: 'opportunity', title: '기회', rows: a.opportunities, name: (o) => o.name, href: (o) => `/sales/opportunities/${o.id}`,
      lines: [['단계', (o) => o.stage_label], ['금액', (o) => moneySf(o.amount, o.currency)], ['예상 마감일', (o) => fmtDateSf(o.close_date)]], cols: [['기회 소유자', (o) => o.owner_name]],
      create: w && ['새로 만들기', () => setModal({ type: 'opp' })], empty: '기회가 없습니다.',
      menu: (o) => w && [['편집', () => editOpp(o)], ['삭제', remove(`기회 '${o.name}'`, `/sales/opportunities/${o.id}`), { danger: true }]] },
    { key: 'contacts', type: 'contact', title: '연락처', rows: a.contacts, name: (x) => x.name, href: (x) => `/sales/contacts/${x.id}`, icon: true,
      tag: (x) => (x.is_active ? x.is_primary && '주 담당' : '사용중지'),
      lines: [['직급', (x) => x.title], ['이메일', (x) => <Mail v={x.email} />], ['전화', (x) => <Tel n={x.phone || x.mobile} color="text-info" />]],
      cols: [['휴대폰', (x) => <Tel n={x.mobile} color="text-info" />], ['부서', (x) => x.department]],
      create: w && ['새로 만들기', () => setModal({ type: 'contact' })], empty: '연락처가 없습니다.',
      menu: (x) => w && [['편집', () => setModal({ type: 'contact', x })], ['삭제', remove(`연락처 '${x.name}'`, `/sales/contacts/${x.id}`), { danger: true }]] },
    { key: 'files', type: 'file', title: '파일', rows: fileRows, name: (f) => f.file_name, open: (f) => !f.from_sf && (() => files.open(f)), icon: true,
      sub: (f) => [fmtDateSf(kstDate(f.created_at)), f.size ? size(f.size) : '', ext(f.file_name)].filter(Boolean).join(' • '),
      note: (f) => f.from_sf && '원본은 Salesforce 에 있음',
      lines: [], cols: [['날짜', (f) => fmtDateSf(kstDate(f.created_at))], ['크기', (f) => (f.size ? size(f.size) : '')], ['올린 사람', (f) => f.by], ['비고', (f) => f.from_sf && '원본은 Salesforce 에 있음']],
      create: w && [files.busy ? '올리는 중…' : '파일 추가', () => !files.busy && pick.current.click()], drop: w && files.upload, error: files.error,
      empty: w ? '파일이 없습니다. 여기에 끌어다 놓아도 올라갑니다.' : '파일이 없습니다.',
      menu: (f) => !f.from_sf && [['내려받기', () => files.save(f)], w && ['삭제', () => files.remove(f), { danger: true }]] },
    { key: 'notes', type: 'note', title: '노트', rows: a.notes, name: (n) => n.title, open: (n) => () => setModal({ type: 'note', x: n }), icon: true,
      sub: (n) => [fmtDateSf(kstDate(n.updated_at ?? n.created_at)), n.by].filter(Boolean).join(' • '), note: (n) => n.body,
      lines: [], cols: [['내용', (n) => <span className="line-clamp-2 whitespace-pre-line">{n.body}</span>], ['작성자', (n) => n.by], ['날짜', (n) => fmtDateSf(kstDate(n.updated_at ?? n.created_at))]],
      create: w && ['새로 만들기', () => setModal({ type: 'note' })], empty: '노트가 없습니다.',
      menu: (n) => w && n.can_edit && [['편집', () => setModal({ type: 'note', x: n })], ['삭제', remove(`노트 '${n.title}'`, `/sales/note/${n.id}`), { danger: true }]] },
    { key: 'quotes', type: 'quote', title: '견적', rows: more.quotes, name: (q) => q.quote_no, href: (q) => `/sales/quotes/${q.id}`,
      lines: [['상태', (q) => q.status_label], ['금액', (q) => moneySf(q.subtotal, q.currency)], ['견적일', (q) => fmtDateSf(q.quote_date)]], cols: [['제목', (q) => q.title]],
      create: w && ['새로 만들기', () => navigate(`/sales/quotes/new?customer_id=${id}`)], empty: '견적이 없습니다.' },
    { key: 'orders', type: 'order', title: '수주', rows: a.orders, name: (o) => o.order_no, href: (o) => `/sales/orders/${o.id}`,
      lines: [['진행', (o) => (o.status === 'open' ? o.deal?.stage_label ?? o.status_label : o.status_label)], ['공급가액', (o) => moneySf(o.subtotal, o.currency)], ['수주일', (o) => fmtDateSf(o.order_date)]], cols: [['담당', (o) => o.owner_name]],
      empty: '수주가 없습니다.' },
    { key: 'projects', type: 'project', title: '프로젝트', rows: more.projects, name: (p) => p.name, href: (p) => `/sales/projects/${p.id}`,
      lines: [['상태', (p) => p.status_label], ['진행률', (p) => `${p.progress}%`], ['종료일', (p) => fmtDateSf(p.end_date)]], cols: [['담당', (p) => p.owner_name]], empty: '프로젝트가 없습니다.' },
    { key: 'cases', type: 'case', title: 'VOC', rows: more.cases, name: (k) => `${k.case_no} ${k.subject}`, href: (k) => `/sales/cases/${k.id}`,
      lines: [['상태', (k) => k.status_label], ['중요도', (k) => k.priority_label], ['접수일', (k) => fmtDateSf(kstDate(k.created_at))]], cols: [['담당', (k) => k.owner_name]],
      create: w && ['새로 만들기', () => navigate(`/sales/cases?new=1&customer_id=${id}`)], empty: 'VOC가 없습니다.' },
  ]

  const close = () => setModal(null)
  const ui = a && (
    <>
      <input ref={pick} type="file" multiple className="hidden" onChange={(e) => { const fs = [...e.target.files]; e.target.value = ''; files.upload(fs) }} />
      {modal?.type === 'edit' && <AccountEditForm a={a} meta={meta} onClose={close} onSaved={saved} />}
      {modal?.type === 'owner' && <OwnerForm a={a} meta={meta} onClose={close} onSaved={saved} />}
      {modal?.type === 'note' && <NoteForm accountId={a.id} note={modal.x} canWrite={w} onClose={close} onSaved={saved} />}
      {modal?.type === 'contact' && <ContactForm meta={meta} contact={modal.x} initial={{ customer_id: a.id }} onClose={close} onSaved={saved} />}
      {modal?.type === 'opp' && <OppForm meta={meta} opp={modal.x} initial={{ customer_id: a.id }} onClose={close} onSaved={saved} />}
    </>
  )
  return { a, w, meta, error, load, lists, setModal, ui }
}

export function AccountDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [tab, setTab] = useState('related')
  const [side, setSide] = useState('activity')
  const [busy, setBusy] = useState(false)
  const { a, w, meta, error, load, lists, setModal, ui } = useAccount(id)
  useEffect(() => { api(`/sales/accounts/${id}/viewed`, { method: 'POST' }).catch(() => {}) }, [id]) // 최근 조회 항목. 실패해도 상세는 보여 준다
  if (error || !a) return <Loading error={error} />
  const c = a.customer
  const addr = [c.address, a.country_label].filter(Boolean)
  const edit = () => setModal({ type: 'edit' })
  const follow = async () => {
    setBusy(true)
    try {
      await api(`/sales/accounts/${a.id}/follow`, { method: a.following ? 'DELETE' : 'POST' })
      await load()
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const del = async () => { if (await confirmDelete(`계정 '${a.name}'`, `/sales/accounts/${a.id}`, 'ERP 고객 정보도 함께 지워집니다.')) navigate('/sales/accounts') }
  const owner = ownerFull(a)

  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className={a1} to="/sales/accounts">계정</Link> ›</div>
      <RecordHeader type="account" title={a.name} sub={a.is_active ? null : '사용중지'}
        fields={[
          { label: '전화', value: <Tel n={a.phone} color="text-info" /> },
          { label: '청구지', value: addr.length > 0 && (c.address
            ? <a className={`block max-w-[260px] whitespace-pre-line break-words ${a1}`} target="_blank" rel="noreferrer" title="지도에서 보기" href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(addr.join(' '))}`}>{addr.join('\n')}</a> : addr[0]) },
          { label: '웹사이트', value: a.website && <a className={a1} href={webUrl(a.website)} target="_blank" rel="noreferrer">{a.website}</a> },
          { label: '계정 소유자', value: <span className="inline-flex items-center gap-1.5" title={!a.owner_name && a.sf_owner_name ? 'Salesforce 의 원래 소유자입니다. 이 앱에는 담당자가 없습니다.' : undefined}>
            <span className={a.owner_name ? '' : 'text-slate-500'}>{owner || '(없음)'}</span>
            {w && <button type="button" className="text-slate-500 hover:text-info" title="계정 소유자 변경" aria-label="계정 소유자 변경" onClick={() => setModal({ type: 'owner' })}><Icon name="users" className="h-4 w-4" /></button>}
          </span> },
          { label: '계정 레코드 유형', value: a.record_type },
          { label: '사업부', value: a.division },
        ]}>
        <button className={a.following ? 'btn-primary' : 'btn-secondary'} disabled={busy} aria-pressed={a.following} title={`팔로우하는 사람 ${a.follower_count}명. 팔로우한 계정의 글은 Chatter 의 '팔로우하는 계정'에 모입니다.`} onClick={follow}>{a.following ? '✓ 팔로우 중' : '+ 팔로우'}</button>
        {w && (
          <span className="flex [&>button+button]:-ml-px [&>button+button]:rounded-l-none [&>button:not(:last-child)]:rounded-r-none">
            <button className="btn-secondary" onClick={edit}>편집</button>
            <button className="btn-secondary" onClick={del}>삭제</button>
            <button className="btn-secondary" onClick={() => setModal({ type: 'note' })}>새 노트</button>
          </span>
        )}
      </RecordHeader>

      <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(360px,34%)]">
        <div className="card p-0">
          <Tabs tabs={[['related', '관련됨'], ['detail', '세부 사항']]} value={tab} onChange={setTab} />
          {tab === 'related' ? (
            <div className="space-y-3 p-3">
              <Duplicates rows={a.duplicates} />
              {lists.map((l) => <Related key={l.key} l={l} to={`/sales/accounts/${a.id}/${l.key}`} />)}
            </div>
          ) : <Detail a={a} c={c} meta={meta} owner={owner} onEdit={w && edit} />}
        </div>
        <div className="card p-0">
          <Tabs tabs={[['activity', '활동'], ['chatter', 'Chatter']]} value={side} onChange={setSide} />
          {side === 'activity' ? <Timeline key={a.id} customerId={a.id} contacts={a.contacts} opportunities={a.opportunities} onChange={load} /> : <PostPanel bare type="account" id={a.id} />}
        </div>
      </div>
      {ui}
    </>
  )
}

function Duplicates({ rows }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="card px-4 py-2.5 text-[13.5px]">
      <div className="flex items-center gap-2">
        <span className="flex h-6 w-6 flex-none items-center justify-center rounded text-white" style={{ background: rows.length ? '#c2410c' : '#d9822b' }}><Icon name={rows.length ? 'alert' : 'layers'} className="h-4 w-4" /></span>
        {rows.length ? <>이 계정과 중복될 수 있는 항목이 {rows.length}개 있습니다.<button type="button" className={`ml-1 ${a1}`} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? '숨기기' : '중복 항목 보기'}</button></>
          : '이 계정의 잠재적인 중복 항목이 없습니다.'}
      </div>
      {open && <ul className="mt-2 space-y-1 pl-8">{rows.map((x) => <li key={x.id}><Link className={a1} to={`/sales/accounts/${x.id}`}>{x.name}</Link> <span className="text-slate-500">· 같은 {x.why.join(', ')}</span></li>)}</ul>}
    </div>
  )
}

const Title = ({ l, r, className = '' }) => {
  const run = l.open?.(r)
  if (l.href) return <Link className={`break-words ${a1} ${className}`} to={l.href(r)}>{l.name(r)}</Link>
  return run ? <button type="button" className={`break-all text-left ${a1} ${className}`} onClick={run}>{l.name(r)}</button> : <span className={`break-all ${className}`}>{l.name(r)}</span>
}

// 관련 목록 카드: 3칸씩 6개까지
function Related({ l, to }) {
  const [over, setOver] = useState(false)
  const n = l.rows.length
  const drop = l.drop && {
    onDragOver: (e) => { e.preventDefault(); setOver(true) }, onDragLeave: () => setOver(false),
    onDrop: (e) => { e.preventDefault(); setOver(false); l.drop([...e.dataTransfer.files]) },
  }
  return (
    <div {...drop} style={over ? { outline: '2px dashed var(--info)', borderRadius: 10 } : undefined}>
      <Section type={l.type} title={<Link className="hover:underline" to={to}>{l.title}</Link>} count={n > MAX ? `${MAX}+` : n}
        action={l.create && <button type="button" className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={l.create[1]}>{l.create[0]}</button>}>
        {l.error && <p className="whitespace-pre-line px-4 pt-2 text-[12.5px] text-red-600">{l.error}</p>}
        {n ? (
          <div className="grid gap-x-5 gap-y-4 px-4 py-3 sm:grid-cols-2 2xl:grid-cols-3">
            {l.rows.slice(0, MAX).map((r) => (
              <div key={r.id} className="flex min-w-0 items-start gap-2 text-[13px]">
                <div className="min-w-0 flex-1">
                  <div><Title l={l} r={r} className="font-medium" />{l.tag?.(r) && <span className="ml-1.5 whitespace-nowrap rounded bg-slate-100 px-1 text-[11px] text-slate-600">{l.tag(r)}</span>}</div>
                  {l.sub && <div className="text-[12px] text-slate-500">{l.sub(r)}</div>}
                  {l.note?.(r) && <div className="line-clamp-2 text-[12px] text-slate-500">{l.note(r)}</div>}
                  {l.lines.length > 0 && (
                    <dl className="mt-0.5 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 text-[12.5px]">
                      {l.lines.map(([k, f]) => <div key={k} className="contents"><dt className="whitespace-nowrap text-slate-500">{k}:</dt><dd className="min-w-0 break-words">{f(r)}</dd></div>)}
                    </dl>
                  )}
                </div>
                <RowMenu items={(l.menu?.(r) || []).filter(Boolean)} label={`${l.name(r)} 메뉴`} />
              </div>
            ))}
          </div>
        ) : <Empty>{l.empty}</Empty>}
        {n > 0 && <div className="border-t py-2 text-center text-[13px]" style={{ borderColor: 'var(--border)' }}><Link className={a1} to={to} aria-label={`${l.title} 모두 보기`}>모두 보기</Link></div>}
      </Section>
    </div>
  )
}

// [모두 보기]: 관련 목록 하나를 표로
export function AccountRelated() {
  const { id, list } = useParams()
  const { a, error, lists, ui } = useAccount(id)
  const l = lists.find((x) => x.key === list)
  const pg = usePaged(l?.rows, 20)
  if (error || !a) return <Loading error={error} />
  if (!l) return <p className="text-sm">없는 목록입니다. <Link className={a1} to={`/sales/accounts/${id}`}>계정으로 돌아가기</Link></p>
  const cols = [...l.lines, ...l.cols]
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className={a1} to="/sales/accounts">계정</Link> › <Link className={a1} to={`/sales/accounts/${a.id}`}>{a.name}</Link> ›</div>
      <ListHeader type={l.type} label={a.name} title={l.title}>{l.create && <button type="button" className="btn-primary" onClick={l.create[1]}>{l.create[0]}</button>}</ListHeader>
      <div className="card p-0">
        {l.error && <p className="whitespace-pre-line px-4 py-2 text-[12.5px] text-red-600">{l.error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>{{ files: '제목', notes: '제목', quotes: '견적번호', orders: '수주번호', contacts: '이름' }[l.key] ?? `${l.title} 이름`}</th>{cols.map(([k]) => <th key={k}>{k}</th>)}{l.menu && <th className="w-10"><span className="sr-only">메뉴</span></th>}</tr></thead>
            <tbody>
              {pg.rows.map((r) => (
                <tr key={r.id}><td><Title l={l} r={r} /></td>{cols.map(([k, f]) => <td key={k}>{f(r)}</td>)}{l.menu && <td><RowMenu items={(l.menu(r) || []).filter(Boolean)} label={`${l.name(r)} 메뉴`} /></td>}</tr>
              ))}
              {!l.rows.length && <tr><td colSpan={cols.length + 2}><Empty>{l.empty}</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <Pager pg={pg} excel={`${a.name} ${l.title}`} />
      </div>
      {ui}
    </>
  )
}

const H = ({ children }) => <h3 className="mb-2 rounded bg-slate-100 px-2 py-1.5 text-[13.5px] font-bold">{children}</h3>

// 세부 사항: 연필을 누르면 편집 창
function Detail({ a, c, meta, owner, onEdit }) {
  const F = ({ label, children, wide, fixed }) => (
    <div className={`group relative ${wide ? 'col-span-2' : ''}`}>
      <Field label={label}>{children}</Field>
      {onEdit && !fixed && <button type="button" className="absolute right-0 top-1 text-slate-400 opacity-0 hover:text-info focus:opacity-100 group-hover:opacity-100" title={`${label} 편집`} aria-label={`${label} 편집`} onClick={onEdit}><Icon name="pencil" className="h-3.5 w-3.5" /></button>}
    </div>
  )
  const grid = 'grid grid-cols-2 gap-x-4 gap-y-2 px-1 sm:gap-x-6'
  return (
    <div className="space-y-5 p-4">
      <section><H>계정 정보</H>
        <div className={grid}>
          {F({ label: '업체명', children: c.name })}
          {F({ label: '계정 소유자', children: owner && `${owner}${a.owner_name ? '' : ' (Salesforce 소유자, 이 앱에는 담당자 없음)'}` })}
          {F({ label: '계정 레코드 유형', children: a.record_type, fixed: true })}
          {F({ label: '사업부', children: a.division })}
          {F({ label: '국가', children: a.country_label })}
          {F({ label: '전화', children: c.phone && <Tel n={c.phone} color="text-info" /> })}
          {F({ label: '이메일', children: c.email && <Mail v={c.email} /> })}
          {F({ label: '웹사이트', children: a.website && <a className={a1} href={webUrl(a.website)} target="_blank" rel="noreferrer">{a.website}</a> })}
          {F({ label: '거래 구분', children: meta?.account_types?.[a.account_type] })}
          {F({ label: '등급', children: meta?.ratings?.[a.rating] })}
          {F({ label: '업종', children: a.industry })}
          {F({ label: '직원 수', children: a.employees != null && Number(a.employees).toLocaleString() })}
          {F({ label: '연매출', children: a.annual_revenue != null && money(a.annual_revenue) })}
          {F({ label: '통화', children: c.currency })}
          {F({ label: '설명', children: a.description, wide: true })}
        </div>
      </section>
      <section><H>주소 정보</H>
        <div className={grid}>
          {F({ label: '청구지', children: [c.address, a.country_label].filter(Boolean).join('\n') })}
          {F({ label: '배송지 (Salesforce 원본)', children: a.shipping_address, fixed: true })}
        </div>
      </section>
      <section><H>사업자·결제 정보</H>
        <div className={grid}>
          {F({ label: '정식 상호', children: c.legal_name })}
          {F({ label: '사업자번호', children: c.biz_no })}
          {F({ label: '대표자', children: c.ceo })}
          {F({ label: '업태 / 종목', children: [c.biz_type, c.biz_item].filter(Boolean).join(' / ') })}
          {F({ label: '결제조건 (M.MFG 고객 화면에서 수정)', children: c.payment_terms, fixed: true })}
          {F({ label: '결제 기일', children: a.payment_days != null && `선적 후 ${a.payment_days}일` })}
        </div>
      </section>
      <section><H>시스템 정보</H>
        <div className={grid}>
          {F({ label: '생성 일자', children: fmtDateTimeSf(c.created_at), fixed: true })}
          {F({ label: '최종 수정 일자', children: fmtDateTimeSf(a.updated_at), fixed: true })}
          {F({ label: '마지막 활동', children: fmtDateSf(a.last_activity), fixed: true })}
        </div>
      </section>
    </div>
  )
}

const BASIC = ['name', 'legal_name', 'is_foreign', 'biz_no', 'ceo', 'biz_type', 'biz_item', 'phone', 'email', 'address', 'country', 'currency']

// 편집: 고객 기본정보 + 영업 정보
function AccountEditForm({ a, meta, onClose, onSaved }) {
  const [c, setC] = useState(() => Object.fromEntries(BASIC.map((k) => [k, a.customer[k] ?? ''])))
  const [p, setP] = useState(() => Object.fromEntries(PROFILE.map((k) => [k, a[k] ?? ''])))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const setp = (k) => (e) => setP({ ...p, [k]: e.target.value })
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const customer = Object.fromEntries(BASIC.map((k) => [k, c[k] === '' ? null : c[k]]))
      await api(`/sales/accounts/${a.id}`, { method: 'PUT', body: { customer: { ...customer, currency: c.is_foreign ? c.currency : 'KRW' }, profile: profileBody(p) } })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  const input = (k, label, props = {}) => (
    <div className={props.wide ? 'col-span-2' : ''}><label className="label" htmlFor={`acc-${k}`}>{label}</label>
      <input id={`acc-${k}`} className="input" value={c[k]} onChange={(e) => setC({ ...c, [k]: e.target.value })} autoFocus={props.focus} placeholder={props.placeholder} /></div>
  )
  return (
    <Modal title={`${a.name} 편집`} onClose={onClose}>
      <form onSubmit={save} className="space-y-4">
        <div>
          <div className="mb-2 text-[13px] font-bold">계정 정보 <span className="font-normal text-slate-500">— ERP 고객 정보도 함께 바뀝니다</span></div>
          <div className="grid grid-cols-2 gap-3">
            {input('name', '업체명 *', { wide: true, focus: true })}
            <label className="col-span-2 flex items-center gap-1.5 text-sm"><input type="checkbox" checked={!!c.is_foreign} onChange={(e) => setC({ ...c, is_foreign: e.target.checked })} />해외 계정</label>
            {input('phone', '전화')}
            {input('email', '이메일')}
            {input('address', '청구지 주소', { wide: true })}
            {input('country', '국가')}
            {c.is_foreign ? (
              <div><label className="label" htmlFor="acc-currency">통화</label><select id="acc-currency" className="input" value={c.currency} onChange={(e) => setC({ ...c, currency: e.target.value })}>{CURRENCIES.map((x) => <option key={x}>{x}</option>)}</select></div>
            ) : input('biz_no', '사업자번호', { placeholder: '000-00-00000' })}
            {input('legal_name', '정식 상호')}
            {input('ceo', '대표자')}
            {input('biz_type', '업태')}
            {input('biz_item', '종목')}
          </div>
        </div>
        <ProfileFields p={p} setp={setp} meta={meta} full />
        <p className="text-[12px] text-slate-500">사업부는 설명의 ‘사업부: ADAS해외’ 줄에서 읽습니다. 바꾸려면 그 줄을 고치세요.</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy || !c.name.trim()}>저장</button></div>
      </form>
    </Modal>
  )
}

function OwnerForm({ a, meta, onClose, onSaved }) {
  const [v, setV] = useState(String(a.owner_id ?? ''))
  const [error, setError] = useState('')
  const save = async (e) => {
    e.preventDefault()
    try {
      await api(`/sales/accounts/${a.id}/profile`, { method: 'PUT', body: profileBody({ ...a, owner_id: v }) })
      onSaved()
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title="계정 소유자 변경" onClose={onClose} size="max-w-[420px]">
      <form onSubmit={save} className="space-y-3">
        <div><label className="label" htmlFor="acc-owner">새 소유자</label><select id="acc-owner" className="input" value={v} onChange={(e) => setV(e.target.value)}><option value="">(없음)</option><OwnerOptions meta={meta} value={v} /></select></div>
        <p className="text-[12.5px] text-slate-500">이 계정의 소유자만 바뀝니다. 기회·연락처의 담당자는 그대로입니다.</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={v === String(a.owner_id ?? '')}>변경</button></div>
      </form>
    </Modal>
  )
}

// 노트 보기·쓰기. Salesforce 에서 온 노트와 남이 쓴 노트는 보기만
function NoteForm({ accountId, note, canWrite, onClose, onSaved }) {
  const edit = canWrite && (!note || note.can_edit)
  const [f, setF] = useState({ title: note?.title ?? '', body: note?.body ?? '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api(note ? `/sales/note/${note.id}` : `/sales/notes/account/${accountId}`, { method: note ? 'PUT' : 'POST', body: f })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  if (!edit) {
    return (
      <Modal title={note.title} onClose={onClose}>
        <div className="whitespace-pre-wrap break-words text-[14px]">{note.body || <span className="text-slate-500">내용이 없습니다.</span>}</div>
        <p className="mt-4 text-[12.5px] text-slate-500">{note.by && `${note.by} · `}{fmtDateTimeSf(note.created_at)}{note.from_sf && ' · Salesforce 백업에는 노트의 앞부분만 있습니다. 전체는 Salesforce 에서 보세요.'}</p>
      </Modal>
    )
  }
  return (
    <Modal title={note ? '노트 편집' : '새 노트'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <div><label className="label" htmlFor="note-title">제목 *</label><input id="note-title" className="input" maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} autoFocus /></div>
        <div><label className="label" htmlFor="note-body">내용</label><textarea id="note-body" className="input" rows={10} value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} /></div>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy || !f.title.trim()}>저장</button></div>
      </form>
    </Modal>
  )
}
