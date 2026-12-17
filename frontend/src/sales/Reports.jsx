import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, downloadFile } from '../api'
import { useAuth } from '../auth'
import { WeeklyReport } from './Team'
import { ObjIcon, Empty, ListHeader, OwnerOptions, Tabs, fmtDate, moneyList, moneySf, useAccountOptions, useMeta, useOwnerFilter } from './common'
import { fmtDateTime, mondayOf, monthEnd, monthStart, quarterEnd, quarterStart, shiftDays, shiftMonth, thisMonth, thisYear, todayStr } from '../time'

// 분석 > 보고서 (SNU 앱과 같은 구성): 저장한 보고서 목록 + 기본 보고서(조건을 고르고 [보고서 생성]) + 결과.
// 조건은 주소에 남으므로 주소를 복사하면 같은 보고서가 열린다.
const KINDS = {
  activities: { label: '영업활동 보고서', note: '기간 안에 실제로 한 통화·미팅·이메일·업무를 셉니다. 담당자별·계정별로 얼마나 만났는지 볼 때 씁니다.',
    basis: '활동일 기준 · 메모 제외 · 업무는 완료한 것만', groups: [['owner', '담당자별'], ['account', '계정별'], ['month', '월별'], ['kind', '종류별']] },
  opportunities: { label: '파이프라인·수주 보고서', note: '기간 안에 마감(예정)인 기회를 금액과 함께 집계합니다. 그룹 기준을 바꾸면 같은 숫자를 다르게 볼 수 있습니다.',
    basis: '예상 마감일 기준 · 금액은 통화별로 따로 집계', groups: [['owner', '담당자별'], ['account', '계정별'], ['product', '제품별'], ['stage', '단계별'], ['month', '월별'], ['source', '경로별']] },
  orders: { label: '수주 내역 보고서', note: '기간 안의 수주(주문)를 공급가액으로 집계합니다.',
    basis: '수주일 기준 · 취소 제외 · 금액은 통화별로 따로 집계', groups: [['month', '월별'], ['account', '계정별'], ['owner', '담당자별'], ['product', '제품별']] },
  weekly: { label: '주간 보고', note: '한 주 동안의 활동·기회·수주와 다음 주 할 일을 담당자별로 모읍니다.' },
}
const PERIODS = { this_week: '이번 주', last_week: '지난 주', this_month: '이번 달', last_month: '지난 달', this_quarter: '이번 분기', this_year: '올해', custom: '직접 지정' }

function rangeOf(key) {
  const ym = thisMonth()
  const mon = mondayOf(todayStr())
  return {
    this_week: [mon, shiftDays(mon, 6)], last_week: [shiftDays(mon, -7), shiftDays(mon, -1)],
    this_month: [monthStart(ym), monthEnd(ym)], last_month: [monthStart(shiftMonth(ym, -1)), monthEnd(shiftMonth(ym, -1))],
    this_quarter: [quarterStart(ym), quarterEnd(ym)], this_year: [`${thisYear()}-01-01`, `${thisYear()}-12-31`],
  }[key]
}

// 2026년 12월 / 2026년 4분기 / 2026년 / 그 밖은 날짜 그대로
function periodTitle(from, to) {
  const y = from.slice(0, 4)
  if (from === monthStart(from) && to === monthEnd(from)) return `${y}년 ${Number(from.slice(5, 7))}월`
  if (from === quarterStart(from) && to === quarterEnd(from)) return `${y}년 ${Math.ceil(Number(from.slice(5, 7)) / 3)}분기`
  if (from === `${y}-01-01` && to === `${y}-12-31`) return `${y}년`
  return `${from} ~ ${to}`
}

const BLANK = { period: 'this_month', from: '', to: '', group: '', owner: '', account: '', division: '' }

// 주소의 조건 → 값 (모르는 값은 기본값으로)
function read(sp, kind) {
  const c = Object.fromEntries(Object.entries(BLANK).map(([k, v]) => [k, sp.get(k) ?? v]))
  if (!PERIODS[c.period] || (c.period === 'custom' && !(c.from && c.to))) c.period = BLANK.period
  if (!KINDS[kind].groups?.some(([k]) => k === c.group)) c.group = KINDS[kind].groups?.[0][0] ?? ''
  if (c.period !== 'custom') [c.from, c.to] = rangeOf(c.period)
  return c
}

export function ReportsPage() {
  const [sp, setSp] = useSearchParams()
  const kind = Object.hasOwn(KINDS, sp.get('type') ?? '') ? sp.get('type') : 'opportunities'
  return (
    <>
      <Library />
      <div className="card no-print mb-3 p-0">
        <div className="flex items-start gap-2.5 px-4 pb-1 pt-3.5">
          <ObjIcon type="forecast" size={24} />
          <div>
            <h2 className="text-[15.5px] font-bold">기본 보고서 — {KINDS[kind].label}</h2>
            <p className="text-[12.5px] text-slate-500">{KINDS[kind].note}</p>
          </div>
        </div>
        <div className="overflow-x-auto overflow-y-hidden whitespace-nowrap"><Tabs tabs={Object.entries(KINDS).map(([k, v]) => [k, v.label])} value={kind} onChange={(k) => setSp({ type: k })} /></div>
        {kind === 'weekly' ? <Weekly /> : <Conditions key={sp.toString()} kind={kind} sp={sp} setSp={setSp} />}
      </div>
      {kind !== 'weekly' && <Result kind={kind} c={read(sp, kind)} />}
    </>
  )
}

function Weekly() {
  const meta = useMeta()
  const [owner, setOwner] = useOwnerFilter('reports')
  return <WeeklyReport owner={owner} setOwner={setOwner} meta={meta} />
}

// 저장한 보고서: 내 것 / 모두 (공유된 것 포함)
function Library() {
  const { can } = useAuth()
  const [rows, setRows] = useState(null)
  const [scope, setScope] = useState('all')
  const [error, setError] = useState('')
  useEffect(() => { api('/sales/report-builder/saved').then(setRows).catch((e) => setError(e.message)) }, [])
  const shown = (rows ?? []).filter((r) => scope === 'all' || r.mine)
  return (
    <div className="no-print">
      <ListHeader type="forecast" label="보고서" title="보고서" note="저장해 둔 보고서를 열거나, 새 보고서를 만들어 열·필터·그룹을 직접 고릅니다.">
        <Link className="btn-primary" to="/sales/reports/new">새 보고서</Link>
      </ListHeader>
      <div className="card mb-3 p-0">
        <Tabs tabs={[['mine', '내 보고서'], ['all', '모든 보고서']]} value={scope} onChange={setScope} />
        {error ? <p className="p-4 text-sm text-red-600">{error}</p> : !rows ? <Empty>불러오는 중…</Empty>
          : !shown.length ? <Empty>저장된 보고서가 없습니다. {can('sales.write') && <Link className="text-info hover:underline" to="/sales/reports/new">새 보고서 만들기</Link>}</Empty> : (
            <div className="max-h-[420px] overflow-auto">
              <table className="table">
                <thead><tr><th>보고서 이름</th><th>설명</th><th>유형</th><th>소유자</th><th>수정일</th></tr></thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.id}>
                      <td className="font-semibold"><Link className="text-info hover:underline" to={`/sales/reports/${r.id}`}>{r.name}</Link></td>
                      <td className="text-slate-600">{r.config.description}</td><td className="whitespace-nowrap">{r.type_label}</td>
                      <td className="whitespace-nowrap">{r.owner_name}</td><td className="whitespace-nowrap">{fmtDateTime(r.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </div>
    </div>
  )
}

const Box = ({ label, children }) => <label className="min-w-0"><span className="label">{label}</span>{children}</label>

function Conditions({ kind, sp, setSp }) {
  const meta = useMeta()
  const accounts = useAccountOptions()
  const [divisions, setDivisions] = useState([])
  const [f, setF] = useState(() => read(sp, kind))
  useEffect(() => { api('/sales/reports-meta').then((m) => setDivisions(m.divisions)).catch(() => {}) }, [])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const pick = (e) => { const k = e.target.value; const r = rangeOf(k); setF({ ...f, period: k, ...(r ? { from: r[0], to: r[1] } : {}) }) }
  const day = (k) => (e) => setF({ ...f, period: 'custom', [k]: e.target.value })
  const bad = !f.from || !f.to || f.to < f.from
  const submit = (e) => {
    e.preventDefault()
    const { from, to, ...rest } = f
    const out = { type: kind, ...rest, ...(f.period === 'custom' ? { from, to } : {}) }
    setSp(Object.fromEntries(Object.entries(out).filter(([, v]) => v)))
  }
  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2 p-4">
      <Box label="기간"><select className="input !w-[112px]" value={f.period} onChange={pick}>{Object.entries(PERIODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Box>
      <Box label="직접 지정 (부터)"><input className="input !w-[150px]" type="date" value={f.from} onChange={day('from')} /></Box>
      <Box label="(까지)"><input className="input !w-[150px]" type="date" value={f.to} onChange={day('to')} /></Box>
      <Box label="그룹 기준"><select className="input !w-[108px]" value={f.group} onChange={set('group')}>{KINDS[kind].groups.map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Box>
      <Box label="담당자"><select className="input !w-[130px]" value={f.owner} onChange={set('owner')}><option value="">전체</option><OwnerOptions meta={meta} value={f.owner} /></select></Box>
      <Box label="계정"><select className="input !w-[190px]" value={f.account} onChange={set('account')}><option value="">전체</option>{accounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Box>
      <Box label="사업부"><select className="input !w-[130px]" value={f.division} onChange={set('division')}><option value="">전체</option>{divisions.map((d) => <option key={d} value={d}>{d}</option>)}</select></Box>
      <button className="btn-primary" disabled={bad} title={bad ? '기간을 확인하세요' : undefined}>보고서 생성</button>
      <button type="button" className="px-2 py-2 text-[13px] text-info hover:underline" onClick={() => setSp({ type: kind })}>초기화</button>
      <span className="ml-auto text-[12.5px] text-slate-500">{KINDS[kind].basis}</span>
    </form>
  )
}

// 통화마다 한 줄
const Amounts = ({ m }) => {
  const e = moneyList(m)
  return e.length ? e.map(([c, v]) => <div key={c} className="whitespace-nowrap">{moneySf(v, c)}</div>) : '—'
}
const addUp = (groups) => groups.reduce((m, g) => { Object.entries(g.amount).forEach(([c, v]) => { m[c] = (m[c] ?? 0) + v }); return m }, {})
const num = (v) => Number(v ?? 0).toLocaleString('ko-KR')

const Tile = ({ label, children, sub }) => (
  <div className="rounded-md border px-3.5 py-3" style={{ borderColor: 'var(--border)' }}>
    <div className="text-[12.5px] text-slate-500">{label}</div>
    <div className="text-[19px] font-bold leading-snug">{children}</div>
    {sub && <div className="mt-0.5 text-[12.5px] text-slate-500">{sub}</div>}
  </div>
)

function Result({ kind, c }) {
  const [got, setGot] = useState(null) // { key, r } — 조건이 바뀌면 앞 결과를 그리지 않는다
  const [error, setError] = useState('')
  const params = { group: c.group, date_from: c.from, date_to: c.to, owner_id: c.owner, customer_id: c.account, division: c.division }
  const key = JSON.stringify([kind, params])
  useEffect(() => {
    let live = true
    setError('')
    api(`/sales/reports/${kind}`, { params }).then((r) => live && setGot({ key, r })).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [key])
  const r = got?.key === key ? got.r : null
  const group = KINDS[kind].groups.find(([k]) => k === c.group)[1]
  const View = { opportunities: Opps, orders: Orders, activities: Acts }[kind]
  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-center gap-2 border-b pb-3" style={{ borderColor: 'var(--border)' }}>
        <div>
          <h2 className="text-[16px] font-bold">{KINDS[kind].label} — {periodTitle(c.from, c.to)}</h2>
          <p className="text-[12.5px] text-slate-500">{c.from} ~ {c.to} · {group}<Scope c={c} /></p>
        </div>
        <div className="no-print ml-auto flex gap-2">
          <button className="btn-secondary" disabled={!r} onClick={() => downloadFile(`/sales/reports/${kind}/excel`, params).catch((e) => alert(e.message))}>엑셀 내려받기</button>
          <button className="btn-primary" disabled={!r} onClick={() => window.print()}>인쇄 / PDF로 저장</button>
        </div>
      </div>
      {error ? <p className="pt-4 text-sm text-red-600">{error}</p> : !r ? <Empty>불러오는 중…</Empty> : <View r={r} />}
    </div>
  )
}

// 걸어 둔 조건 (인쇄물에도 남게)
function Scope({ c }) {
  const meta = useMeta()
  const accounts = useAccountOptions()
  const name = (list, id) => list?.find((x) => String(x.id) === id)?.name ?? '…'
  return <>{c.owner && ` · 담당 ${name(meta?.owners, c.owner)}`}{c.account && ` · 계정 ${name(accounts, c.account)}`}{c.division && ` · 사업부 ${c.division}`}</>
}

// 묶음 이름: 계정·제품이면 그 화면으로
const GroupName = ({ r, g }) => {
  const to = g.key && { account: `/sales/accounts/${g.key}`, product: `/sales/products/${g.key}` }[r.group]
  return to ? <Link className="text-info hover:underline" to={to}>{g.label}</Link> : g.label
}
const Table = ({ head, r, row, total }) => (
  <div className="overflow-x-auto">
    <table className="table table-keep">
      <thead><tr>{head.map((h, i) => <th key={h} className={i ? 'text-right' : ''}>{h}</th>)}</tr></thead>
      <tbody>
        {r.groups.map((g) => <tr key={g.key}><td><GroupName r={r} g={g} /></td>{row(g).map((v, i) => <td key={i} className="text-right">{v}</td>)}</tr>)}
        <tr className="bg-slate-50 font-semibold"><td>합계</td>{total.map((v, i) => <td key={i} className="text-right">{v}</td>)}</tr>
      </tbody>
    </table>
  </div>
)
const Tiles = ({ children }) => <div className="my-3 grid gap-3 sm:grid-cols-3">{children}</div>
const None = () => <Empty>이 조건에 맞는 자료가 없습니다. 기간이나 조건을 바꿔 보세요.</Empty>

function Opps({ r }) {
  const won = r.rows.filter((o) => o.stage === 'won').length
  const closed = won + r.rows.filter((o) => o.stage === 'lost').length
  const total = addUp(r.groups)
  return (
    <>
      <Tiles>
        <Tile label="기회">{num(r.rows.length)}건</Tile>
        <Tile label="수주 성공률" sub={closed ? `마감된 ${num(closed)}건 중 ${num(won)}건 수주` : '이 기간에 마감된 기회가 없습니다'}>{closed ? `${Math.round((won * 100) / closed)}%` : '—'}</Tile>
        <Tile label="총 금액"><Amounts m={total} /></Tile>
      </Tiles>
      {!r.groups.length ? <None /> : <>
        <Table r={r} head={[r.group_label, '건수', '수주', '금액']} row={(g) => [num(g.count), num(g.won), <Amounts key="a" m={g.amount} />]} total={[num(r.rows.length), num(won), <Amounts key="a" m={total} />]} />
        {r.group === 'product' && <p className="mt-1.5 text-[12.5px] text-slate-500">기회 하나에 제품이 여럿이면 제품마다 한 번씩 셉니다. 합계 건수는 기회 수입니다.</p>}
        <details className="no-print mt-4">
          <summary className="cursor-pointer text-[13px] font-semibold">기회 목록 ({num(r.rows.length)}건)</summary>
          <div className="mt-2 max-h-[560px] overflow-auto">
            <table className="table">
              <thead><tr><th>기회 이름</th><th>업체명</th><th>단계</th><th className="text-right">금액</th><th className="text-right">확률</th><th>예상 마감일</th><th>소유자</th></tr></thead>
              <tbody>
                {r.rows.map((o) => (
                  <tr key={o.id}>
                    <td><Link className="text-info hover:underline" to={`/sales/opportunities/${o.id}`}>{o.name}</Link></td>
                    <td>{o.customer_name}</td><td className="whitespace-nowrap">{o.stage_label}</td><td className="whitespace-nowrap text-right">{moneySf(o.amount, o.currency)}</td>
                    <td className="text-right">{o.probability}%</td><td className="whitespace-nowrap">{fmtDate(o.close_date)}</td><td className="whitespace-nowrap">{o.owner_name}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </>}
    </>
  )
}

function Orders({ r }) {
  const total = addUp(r.groups)
  const prod = r.group === 'product'
  return (
    <>
      <Tiles>
        <Tile label="수주">{num(r.rows.length)}건</Tile>
        <Tile label="수주한 계정">{num(new Set(r.rows.map((o) => o.customer_name)).size)}곳</Tile>
        <Tile label="총 공급가액"><Amounts m={total} /></Tile>
      </Tiles>
      {!r.groups.length ? <None /> : <Table r={r} head={[r.group_label, '건수', ...(prod ? ['수량'] : []), '공급가액']}
        row={(g) => [num(g.count), ...(prod ? [`${num(g.quantity)} ${g.unit}`] : []), <Amounts key="a" m={g.amount} />]}
        total={[num(r.rows.length), ...(prod ? [''] : []), <Amounts key="a" m={total} />]} />}
    </>
  )
}

function Acts({ r }) {
  const kinds = Object.entries(r.kinds)
  const sum = (k) => r.groups.reduce((t, g) => t + (g[k] ?? 0), 0)
  return (
    <>
      <Tiles>
        <Tile label="총 활동">{num(r.total)}건</Tile>
        <Tile label="접촉 계정">{num(r.accounts)}곳</Tile>
        <Tile label={`${r.group_label} 수`}>{num(r.groups.length)}</Tile>
      </Tiles>
      {!r.groups.length ? <None /> : <Table r={r} head={[r.group_label, ...kinds.map(([, v]) => v), '합계', '접촉 계정']}
        row={(g) => [...kinds.map(([k]) => num(g[k])), <b key="t">{num(g.count)}</b>, num(g.accounts)]}
        total={[...kinds.map(([k]) => num(sum(k))), num(r.total), num(r.accounts)]} />}
    </>
  )
}
