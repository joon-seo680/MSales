import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, fmtDateTime, fmtQty, openFile } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import Modal from '../components/Modal'
import Pager, { usePaged } from '../components/Pager'
import { diffDays } from '../time'
import { Badge, DEAL_COLOR, Empty, Facts, ListHeader, Loading, OwnerSelect, Pills, RecordHeader, Section, fmtDate, money, todayStr, useMeta, useOwnerFilter } from './common'

// 수주 진행 현황 (docs/12): 영업·회계·생산·구매가 같은 화면을 본다.
// 단계는 사람이 고르지 않는다 — PI 발행·생산지시·선적·입금 기록에서 서버가 계산한다
const PAY_COLOR = { paid: 'bg-green-100 text-green-800', late: 'bg-red-100 text-red-700', due: 'bg-amber-100 text-amber-800', waiting: 'bg-slate-100 text-slate-500' }

const PayBadges = ({ d }) => (
  <span className="flex flex-wrap gap-1">{d.installments.map((i) => <Badge key={i.id} cls={PAY_COLOR[i.state]}>{i.text}</Badge>)}</span>
)
const Due = ({ d }) => (d.next_due
  ? <span className={d.next_due.overdue ? 'font-semibold text-red-600' : ''}>{d.next_due.text}<span className="ml-1 text-[11.5px] font-normal" style={{ color: 'var(--text-faint)' }}>{fmtDate(d.next_due.due_date).slice(5)} {d.next_due.label}</span></span> : null)

export function DealBoard() {
  const navigate = useNavigate()
  const { can } = useAuth()
  const meta = useMeta()
  const [sp, setSp] = useSearchParams()
  const [owner, setOwner] = useOwnerFilter('deals')
  const [q, setQ] = useState('')
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  const view = sp.get('view') ?? '' // '' 진행 중 | overdue | all | 단계
  const rows = r?.rows ?? []
  const pg = usePaged(rows, 20, 'sales-deals')
  const load = () => {
    const special = ['', 'overdue', 'all'].includes(view)
    return api('/sales/deals', { params: { q, owner_id: owner, stage: special ? '' : view, overdue: view === 'overdue' ? true : '', include_done: view === 'all' ? true : '' } })
      .then((x) => { setR(x); setError('') }).catch((e) => setError(e.message))
  }
  useEffect(() => { load() }, [view, owner])
  const c = r?.counts ?? {}
  const live = ['new', 'pi', 'ordered', 'produced', 'shipped']
  const tabs = [['', '진행 중', live.reduce((t, k) => t + (c[k] ?? 0), 0)], ['overdue', '입금 기한 지남', r?.overdue_count ?? 0],
    ...Object.entries(r?.stages ?? {}).filter(([k]) => k !== 'cancelled').map(([k, v]) => [k, v, c[k]]), ['all', '전체']]
  return (
    <>
      <ListHeader type="deal" title="수주 진행 현황">
        {can('sales.write') && <Link className="btn-secondary" to="/sales/quotes">견적에서 수주 등록</Link>}
      </ListHeader>
      <div className="card p-0">
        <form className="flex flex-wrap items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }} onSubmit={(e) => { e.preventDefault(); load() }}>
          <Pills tabs={tabs} value={view} onChange={(k) => setSp(k ? { view: k } : {})} />
          <div className="ml-auto flex flex-wrap gap-2">
            {can('sales.read') && <OwnerSelect value={owner} onChange={setOwner} meta={meta} className="input w-[130px]" />}
            <input className="input w-[230px]" placeholder="PI·수주번호·고객 PO·거래처 (Enter)" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </form>
        {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>거래처</th><th>PI · 수주번호</th><th className="text-right">금액</th><th>결제조건</th><th>단계</th><th>입금</th><th>다음 기한</th><th>담당</th></tr></thead>
            <tbody>
              {pg.rows.map((d) => (
                <tr key={d.id} className="cursor-pointer" onClick={() => navigate(`/sales/deals/${d.id}`)}>
                  <td className="min-w-[160px] font-semibold text-blue-700">{d.customer_name}</td>
                  <td className="whitespace-nowrap font-mono text-xs">{d.pi_no ?? <span className="text-slate-400">PI 발행 전</span>}<div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{d.order_no} · {fmtDate(d.order_date)}</div></td>
                  <td className="whitespace-nowrap text-right">{money(d.total, d.currency)}</td>
                  <td className="min-w-[130px]">{d.payment_term}</td>
                  <td className="whitespace-nowrap"><Badge cls={DEAL_COLOR[d.stage]}>{d.stage_label}</Badge>
                    {d.ship_wait_days > 0 && <div className="mt-0.5 text-[11.5px] text-amber-700">선적 대기 {d.ship_wait_days}일째</div>}</td>
                  <td className="min-w-[130px]"><PayBadges d={d} /></td>
                  <td className="whitespace-nowrap"><Due d={d} /></td>
                  <td className="whitespace-nowrap">{d.owner_name ?? <span className="text-slate-400">담당 없음</span>}</td>
                </tr>
              ))}
              {r && !rows.length && <tr><td colSpan={8}><Empty>{view === 'overdue' ? '입금 기한이 지난 건이 없습니다.' : '해당하는 건이 없습니다.'}</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <div className="px-4 pb-2"><Pager pg={pg} /></div>
      </div>
    </>
  )
}

// 진행 줄: 수주 → PI → 발주 → 공장 출하 → 선적 → 입금. 지난 단계는 날짜와 함께 채움
export function DealSteps({ d }) {
  const paid = d.installments.filter((i) => i.state === 'paid').length
  const steps = [
    ['PI 발행', d.pi_date, d.pi_no],
    ['발주 완료', d.ordered_date, d.planned_end && !d.produced_date ? `완료 예정 ${fmtDate(d.planned_end)}` : null],
    ['공장 출하', d.produced_date, d.ship_wait_days > 0 ? `선적 대기 ${d.ship_wait_days}일째` : null],
    ['선적 완료', d.shipped_date, null],
    ['입금', d.paid_all ? d.installments.map((i) => i.paid_date).sort().at(-1) : null, d.installments.length ? `${paid}/${d.installments.length}회` : null],
  ]
  const cur = d.status === 'open' ? steps.findIndex(([, done]) => !done) : -1
  return (
    <ol className="flex w-full overflow-x-auto rounded-lg border" style={{ borderColor: 'var(--border)' }}>
      {steps.map(([label, done, sub], i) => (
        <li key={label} aria-current={i === cur ? 'step' : undefined} className={`min-w-[110px] flex-1 px-3 py-2 ${i ? 'border-l border-white' : ''}`}
          style={{ background: i === cur ? 'var(--info)' : done ? '#d7e6f3' : '#f1f4f7', color: i === cur ? '#fff' : done ? '#2f6fa8' : '#5b6675' }}>
          <div className="flex items-center gap-1 text-[12.5px] font-semibold">{done && <Icon name="check" className="h-3.5 w-3.5 flex-none" />}{label}</div>
          <div className="text-[11.5px]">{done ? fmtDate(done) : i === cur ? '다음 할 일' : ' '}{sub && <span className="block truncate" title={sub}>{sub}</span>}</div>
        </li>
      ))}
    </ol>
  )
}

// 입금 회차 표. onPaid·onUnpaid 를 주면 단추가 나온다 (회계)
export function Installments({ d, currency, onPaid, onUnpaid, busy }) {
  if (!d.installments.length) return <Empty>PI 를 발행하면 결제조건대로 입금 회차가 만들어집니다.</Empty>
  return (
    <div className="overflow-x-auto">
      <table className="table">
        <thead><tr><th>회차</th><th className="text-right">비율</th><th className="text-right">금액</th><th>기준</th><th>기한</th><th>상태</th>{onPaid && <th />}</tr></thead>
        <tbody>
          {d.installments.map((i) => (
            <tr key={i.id}>
              <td className="font-semibold">{i.label}</td>
              <td className="text-right">{i.pct}%</td>
              <td className="whitespace-nowrap text-right">{money(i.amount, currency)}</td>
              <td className="whitespace-nowrap">{i.basis === 'pi' ? 'PI 발행일' : '선적일'}{i.days ? ` + ${i.days}일` : ''}</td>
              <td className="whitespace-nowrap">{i.due_date ? fmtDate(i.due_date) : <span className="text-slate-400">선적 후 정해짐</span>}</td>
              <td className="whitespace-nowrap"><Badge cls={PAY_COLOR[i.state]}>{i.text.replace(`${i.label} `, '')}</Badge>
                {i.paid_date && <span className="ml-1 text-[12px] text-slate-500">{fmtDate(i.paid_date)}{i.paid_by_name ? ` · ${i.paid_by_name}` : ''}</span>}</td>
              {onPaid && (
                <td className="whitespace-nowrap text-right">
                  {i.paid_date ? <button type="button" className="text-xs text-red-600 hover:underline" disabled={busy} onClick={() => onUnpaid(i)}>입금 확인 취소</button>
                    : (i.basis === 'pi' || d.shipped_date) && <button type="button" className="btn-primary !px-2.5 !py-1 text-[12px]" disabled={busy} onClick={() => onPaid(i)}>입금 확인</button>}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function DealDetail() {
  const { id } = useParams()
  const { can } = useAuth()
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const [modal, setModal] = useState(null) // 'pi' | 'term' | 'ship' | 'production' | 'link' | {paid: 회차}
  const [busy, setBusy] = useState(false)
  const load = () => api(`/sales/deals/${id}`).then(setD).catch((e) => setError(e.message))
  useEffect(() => { load() }, [id])
  if (!d) return <Loading error={error} />
  const sales = can('sales.read')
  const open = d.status === 'open'
  const act = async (path, ask) => {
    if (ask && !window.confirm(ask)) return
    setBusy(true)
    try {
      setD(await api(`/sales/deals/${id}/${path}`, { method: 'POST' }))
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const complete = async (p) => {
    if (!window.confirm(`생산지시 ${p.order_no} 를 생산완료로 바꿀까요? 연결된 지시가 모두 완료되면 이 건은 '공장 출하'가 됩니다.`)) return
    setBusy(true)
    try {
      await api(`/sales/production-orders/${p.id}/complete`, { method: 'POST' })
      await load()
    } catch (e) {
      alert(e.message)
    } finally {
      setBusy(false)
    }
  }
  const unlink = async (p) => {
    if (!window.confirm(`생산지시 ${p.order_no} 의 연결을 풀까요? 지시 자체는 남습니다.`)) return
    try {
      await api(`/sales/production-orders/${p.id}/link`, { method: 'POST', body: { sales_order_id: null } })
      await load()
    } catch (e) {
      alert(e.message)
    }
  }
  const done = (x) => { setModal(null); setD(x) }
  const linked = new Set(d.productions.map((p) => p.material_id))
  const missing = d.lines.filter((l) => !linked.has(l.material_id))
  const piPdf = (lang) => openFile(`/sales/quotes/${d.quote_id}/documents/pi?lang=${lang}`).catch((e) => alert(e.message))
  const name = sales ? <Link className="text-blue-700 hover:underline" to={`/sales/accounts/${d.customer_id}`}>{d.customer_name}</Link> : d.customer_name
  return (
    <>
      <div className="mb-2 text-[12.5px]"><Link className="text-blue-700 hover:underline" to="/sales/deals">수주 진행 현황</Link> ›</div>
      <RecordHeader type="deal" title={`${d.pi_no ?? d.order_no} · ${d.customer_name}`} sub={<><Badge cls={DEAL_COLOR[d.stage]}>{d.stage_label}</Badge>{d.overdue && <> <Badge cls="bg-red-100 text-red-700">입금 기한 지남</Badge></>}</>}
        fields={[
          { label: '거래처', value: name }, { label: '합계', value: money(d.total, d.currency) }, { label: '결제조건', value: d.payment_term },
          { label: '다음 기한', value: <Due d={d} /> }, { label: '납기', value: fmtDate(d.due_date) }, { label: '담당', value: d.owner_name ?? '담당 없음' }]}>
        {open && !d.pi_no && d.can.pi && <button className="btn-primary" onClick={() => setModal('pi')}>PI 발행</button>}
        {sales && d.pi_no && d.quote_id && <button className="btn-secondary" onClick={() => piPdf(d.is_foreign ? 'en' : 'ko')}>PI 보기 (PDF)</button>}
        {open && d.pi_no && d.can.pi && <button className="btn-secondary" onClick={() => setModal('term')}>결제조건 변경</button>}
        {open && d.pi_no && !d.shipped_date && d.can.ship && <button className="btn-primary" onClick={() => setModal('ship')}>선적 완료</button>}
        {d.shipped_date && d.status !== 'cancelled' && d.can.ship && <button className="btn-secondary" disabled={busy} onClick={() => act('unship', '선적 완료를 취소할까요? 선적일 기준 입금 기한도 함께 지워집니다.')}>선적 완료 취소</button>}
      </RecordHeader>
      {d.close_reason && <p className="mb-3 rounded bg-slate-50 px-3 py-2 text-[13px] text-slate-600">{d.status === 'cancelled' ? '취소' : '완료'} 사유: {d.close_reason}</p>}
      {open && !d.pi_no && !d.can.pi && <p className="mb-3 rounded bg-slate-50 px-3 py-2 text-[13px] text-slate-600">영업 담당자가 PI 를 발행하면 선적·입금을 처리할 수 있습니다.</p>}
      <div className="card mb-3 px-4 py-3"><DealSteps d={d} /></div>
      <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_280px] 2xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-3">
          <Section type="deal" title="입금" count={d.installments.length}>
            <Installments d={d} currency={d.currency} busy={busy} onPaid={d.can.paid && d.status !== 'cancelled' ? (i) => setModal({ paid: i }) : null}
              onUnpaid={(i) => act(`installments/${i.id}/unpaid`, `'${i.label}' 입금 확인을 취소할까요?`)} />
          </Section>
          <Section title="생산지시" count={d.productions.length}
            action={open && d.can.production && <span className="flex gap-1.5">
              <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setModal('link')}>있는 지시 연결</button>
              <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setModal('production')}>새 생산지시</button></span>}>
            {missing.length > 0 && d.productions.length > 0 && open && (
              <p className="border-b px-4 py-2 text-[12.5px] text-amber-800" style={{ borderColor: 'var(--border)' }}>생산지시가 없는 품목: {missing.map((l) => l.name).join(', ')} (재고 출하·외주면 그대로 두어도 됩니다)</p>
            )}
            {d.productions.length ? (
              <div className="overflow-x-auto">
                <table className="table">
                  <thead><tr><th>지시번호</th><th>제품</th><th className="text-right">수량</th><th>완료 예정일</th><th>사양</th><th>상태</th>{d.can.production && <th />}</tr></thead>
                  <tbody>
                    {d.productions.map((p) => (
                      <tr key={p.id}>
                        <td className="whitespace-nowrap font-mono text-xs">{p.order_no}</td><td>{p.material_name}</td>
                        <td className="whitespace-nowrap text-right">{fmtQty(p.quantity)} {p.unit}</td>
                        <td className="whitespace-nowrap">{p.planned_end ? fmtDate(p.planned_end) : <span className="text-amber-700">미정</span>}</td>
                        <td className="max-w-[200px] whitespace-pre-line">{p.spec_note || <span className="text-amber-700">미확정</span>}</td>
                        <td className="whitespace-nowrap"><Badge cls={p.status === 'completed' ? 'bg-green-100 text-green-800' : 'bg-blue-100 text-blue-800'}>{p.status_label}</Badge></td>
                        {d.can.production && <td className="whitespace-nowrap text-right">
                          {p.status === 'approved' && <button type="button" className="btn-secondary !px-2 !py-1 text-[12px]" disabled={busy} onClick={() => complete(p)}>생산완료</button>}
                          {open && <button type="button" className="ml-2 text-xs text-red-600 hover:underline" onClick={() => unlink(p)}>연결 해제</button>}
                        </td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <Empty>연결된 생산지시가 없습니다. 사양과 완료 예정일이 정해지면 '발주 완료'로 바뀝니다.</Empty>}
          </Section>
          <Section title="품목" count={d.lines.length}>
            <div className="overflow-x-auto">
              <table className="table">
                <thead><tr><th>제품</th><th>규격</th><th className="text-right">수량</th><th className="text-right">단가</th><th className="text-right">금액</th></tr></thead>
                <tbody>
                  {d.lines.map((l) => (
                    <tr key={l.id}><td>{l.name}</td><td>{l.spec}</td><td className="whitespace-nowrap text-right">{fmtQty(l.quantity)} {l.unit}</td>
                      <td className="whitespace-nowrap text-right">{money(l.unit_price, d.currency)}</td><td className="whitespace-nowrap text-right">{money(l.amount, d.currency)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
        </div>
        <div className="space-y-3">
          <Section title="연결된 자료">
            <Facts rows={[
              ['수주', sales ? <Link className="text-blue-700 hover:underline" to={`/sales/orders/${d.id}`}>{d.order_no}</Link> : d.order_no],
              ['견적', d.quote_id && (sales ? <Link className="text-blue-700 hover:underline" to={`/sales/quotes/${d.quote_id}`}>{d.quote_no}</Link> : d.quote_no)],
              ['영업기회', d.opportunity_id && (sales ? <Link className="text-blue-700 hover:underline" to={`/sales/opportunities/${d.opportunity_id}`}>{d.opportunity_name}</Link> : d.opportunity_name)],
              ['고객 PO', d.customer_po_no], ['수주일', fmtDate(d.order_date)], ['PI 발행', d.pi_date && `${fmtDate(d.pi_date)}${d.pi_by_name ? ` · ${d.pi_by_name}` : ''}`],
              ['선적', d.shipped_date && `${fmtDate(d.shipped_date)}${d.shipped_by_name ? ` · ${d.shipped_by_name}` : ''}`], ['메모', d.note && <span className="whitespace-pre-line">{d.note}</span>]]} />
          </Section>
          <Section title="발행한 서류" count={d.docs.length}>
            {d.docs.length ? <ul className="divide-y text-[12.5px]">{d.docs.map((x) => <li key={x.id} className="break-all px-4 py-2">{x.file_name}<div className="text-slate-500">{fmtDateTime(x.at)} · {x.by}</div></li>)}</ul>
              : <Empty>발행 기록이 없습니다. 견적 화면의 '수출 서류'에서 남깁니다.</Empty>}
          </Section>
          <Section title="누가 언제 무엇을" count={d.timeline.length}>
            <ol className="px-4 py-3">
              {d.timeline.map((t) => (
                <li key={t.id} className="relative border-l-2 pb-3 pl-3 text-[13px] last:pb-0" style={{ borderColor: 'var(--border)' }}>
                  <span className="absolute -left-[5px] top-1.5 h-2 w-2 rounded-full" style={{ background: 'var(--info)' }} />
                  <b>{t.label}</b>{t.reason && <span className="text-slate-600"> · {t.reason}</span>}
                  <AfterText v={t.after} />
                  <div className="text-[12px]" style={{ color: 'var(--text-faint)' }}>{fmtDateTime(t.at)} · {t.by ?? '(알 수 없음)'}</div>
                </li>
              ))}
            </ol>
          </Section>
        </div>
      </div>
      {modal === 'pi' && <PiModal d={d} onClose={() => setModal(null)} onDone={done} />}
      {modal === 'term' && <TermModal d={d} onClose={() => setModal(null)} onDone={done} />}
      {modal === 'ship' && <DateModal title={`선적 완료 · ${d.pi_no}`} label="선적일 *" path={`/sales/deals/${d.id}/ship`} field="shipped_date" button="선적 완료"
        note="선적일 기준 회차(잔금 등)의 입금 기한이 이 날짜로 정해집니다." onClose={() => setModal(null)} onDone={done} />}
      {modal?.paid && <DateModal title={`입금 확인 · ${modal.paid.label} ${money(modal.paid.amount, d.currency)}`} label="입금일 *" path={`/sales/deals/${d.id}/installments/${modal.paid.id}/paid`} field="paid_date" button="입금 확인"
        note="선적과 모든 회차 입금이 끝나면 이 건은 자동으로 종결됩니다." onClose={() => setModal(null)} onDone={done} />}
      {modal === 'production' && <ProductionModal d={d} onClose={() => setModal(null)} onDone={() => { setModal(null); load() }} />}
      {modal === 'link' && <LinkModal d={d} onClose={() => setModal(null)} onDone={() => { setModal(null); load() }} />}
    </>
  )
}

const KEY_LABEL = { pi_no: 'PI 번호', pi_date: 'PI 발행일', payment_term: '결제조건', production: '생산지시', shipped_date: '선적일', paid_date: '입금일', label: '회차', status: null }
const AfterText = ({ v }) => {
  const s = Object.entries(v ?? {}).filter(([k, x]) => KEY_LABEL[k] && x).map(([k, x]) => `${KEY_LABEL[k]} ${x}`).join(' · ')
  return s ? <div className="text-[12.5px] text-slate-600">{s}</div> : null
}

function useTerms() {
  const [terms, setTerms] = useState([])
  useEffect(() => { api('/sales/payment-terms').then(setTerms).catch(() => {}) }, [])
  return terms
}

const TermPick = ({ terms, value, onChange, total, currency }) => {
  const t = terms.find((x) => String(x.id) === value)
  return (
    <div>
      <label className="label">결제조건 *</label>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">고르세요</option>
        {terms.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
      </select>
      {!terms.length && <p className="mt-1 text-[12px] text-amber-700">등록한 결제조건이 없습니다. <Link className="underline" to="/sales/payment-terms">결제조건 화면</Link>에서 먼저 만드세요.</p>}
      {t && (
        <ul className="mt-2 rounded border px-3 py-2 text-[12.5px]" style={{ borderColor: 'var(--border)' }}>
          {t.lines.map((l, i) => <li key={i} className="flex justify-between"><span>{l.label} {l.pct}% · {l.basis_label}{l.days ? ` + ${l.days}일` : ''}</span><span className="text-slate-500">약 {money((total * l.pct) / 100, currency)}</span></li>)}
        </ul>
      )}
    </div>
  )
}

// 창 공통: 저장 중·오류 처리
function useSave(onDone) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const save = async (path, body) => {
    setBusy(true)
    setError('')
    try {
      onDone(await api(path, { method: 'POST', body }))
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }
  return { busy, error, save }
}

const Foot = ({ busy, error, onClose, ok, disabled }) => (
  <>
    {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
    <div className="flex justify-end gap-2">
      <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
      <button className="btn-primary" disabled={busy || disabled}>{busy ? '저장 중…' : ok}</button>
    </div>
  </>
)

function PiModal({ d, onClose, onDone }) {
  const terms = useTerms()
  const [day, setDay] = useState(todayStr())
  const [tid, setTid] = useState('')
  const s = useSave(onDone)
  return (
    <Modal title={`PI 발행 · ${d.order_no}`} onClose={onClose}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); s.save(`/sales/deals/${d.id}/pi`, { pi_date: day, payment_term_id: Number(tid) }) }}>
        <div><label className="label">PI 발행일 *</label><input className="input" type="date" max={todayStr()} value={day} onChange={(e) => setDay(e.target.value)} /></div>
        <TermPick terms={terms} value={tid} onChange={setTid} total={d.total} currency={d.currency} />
        <p className="text-[12px] text-slate-500">PI 번호는 서버가 발행일의 달 기준으로 매깁니다(PI-연월-번호). 합계 {money(d.total, d.currency)} 을(를) 결제조건대로 나눠 입금 회차를 만듭니다.</p>
        <Foot {...s} onClose={onClose} ok="PI 발행" disabled={!day || !tid} />
      </form>
    </Modal>
  )
}

function TermModal({ d, onClose, onDone }) {
  const terms = useTerms()
  const [tid, setTid] = useState(d.payment_term_id ? String(d.payment_term_id) : '')
  const s = useSave(onDone)
  return (
    <Modal title={`결제조건 변경 · ${d.pi_no}`} onClose={onClose}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); s.save(`/sales/deals/${d.id}/term`, { payment_term_id: Number(tid) }) }}>
        <TermPick terms={terms} value={tid} onChange={setTid} total={d.total} currency={d.currency} />
        <p className="text-[12px] text-slate-500">입금 회차를 새 조건으로 다시 만듭니다. 이미 입금을 확인한 회차가 있으면 바꿀 수 없습니다.</p>
        <Foot {...s} onClose={onClose} ok="변경" disabled={!tid} />
      </form>
    </Modal>
  )
}

function DateModal({ title, label, path, field, button, note, onClose, onDone }) {
  const [day, setDay] = useState(todayStr())
  const s = useSave(onDone)
  return (
    <Modal title={title} onClose={onClose}>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); s.save(path, { [field]: day }) }}>
        <div><label className="label">{label}</label><input className="input" type="date" max={todayStr()} value={day} onChange={(e) => setDay(e.target.value)} autoFocus /></div>
        <p className="text-[12px] text-slate-500">{note}</p>
        <Foot {...s} onClose={onClose} ok={button} disabled={!day} />
      </form>
    </Modal>
  )
}

function ProductionModal({ d, onClose, onDone }) {
  const first = d.lines.find((l) => !d.productions.some((p) => p.material_id === l.material_id)) ?? d.lines[0]
  const [f, setF] = useState({ material_id: String(first?.material_id ?? ''), quantity: String(first?.quantity ?? ''), planned_start: todayStr(), planned_end: '', spec_note: '', note: '' })
  const s = useSave(onDone)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const pick = (e) => {
    const l = d.lines.find((x) => String(x.material_id) === e.target.value)
    setF({ ...f, material_id: e.target.value, quantity: l ? String(l.quantity) : f.quantity })
  }
  return (
    <Modal title={`새 생산지시 · ${d.order_no}`} onClose={onClose}>
      <form className="grid grid-cols-2 gap-3" onSubmit={(e) => { e.preventDefault(); s.save('/sales/production-orders', { ...f, material_id: Number(f.material_id), quantity: Number(f.quantity), planned_end: f.planned_end || null, sales_order_id: d.id }) }}>
        <div><label className="label">제품 *</label><select className="input" value={f.material_id} onChange={pick}>{d.lines.map((l) => <option key={l.id} value={l.material_id}>{l.name}</option>)}</select></div>
        <div><label className="label">수량 *</label><input className="input text-right" type="number" step="any" min="0" value={f.quantity} onChange={set('quantity')} /></div>
        <div><label className="label">시작 예정일 *</label><input className="input" type="date" value={f.planned_start} onChange={set('planned_start')} /></div>
        <div><label className="label">완료 예정일</label><input className="input" type="date" min={f.planned_start} value={f.planned_end} onChange={set('planned_end')} /></div>
        <div className="col-span-2"><label className="label">사양 (색상·라벨·포장 등)</label><textarea className="input" rows={2} value={f.spec_note} onChange={set('spec_note')} /></div>
        <div className="col-span-2"><label className="label">메모</label><input className="input" value={f.note} onChange={set('note')} /></div>
        <p className="col-span-2 text-[12px] text-slate-500">사양과 완료 예정일이 모두 있어야 '발주 완료'로 바뀝니다.</p>
        <div className="col-span-2 space-y-2"><Foot {...s} onClose={onClose} ok="생산지시 등록" disabled={!f.material_id || !(Number(f.quantity) > 0) || !f.planned_start} /></div>
      </form>
    </Modal>
  )
}

function LinkModal({ d, onClose, onDone }) {
  const [rows, setRows] = useState(null)
  const s = useSave(onDone)
  useEffect(() => {
    const ids = new Set(d.lines.map((l) => l.material_id))
    api('/sales/production-orders', { params: { unlinked: true } }).then((r) => setRows(r.filter((p) => ids.has(p.material_id)))).catch(() => setRows([]))
  }, [])
  return (
    <Modal title="생산지시 연결" onClose={onClose} wide>
      <p className="mb-2 text-[12.5px] text-slate-500">아직 수주에 연결되지 않았고, 이 수주의 품목과 같은 제품인 지시만 보입니다.</p>
      {s.error && <p className="mb-2 text-sm text-red-600">{s.error}</p>}
      {rows?.length ? (
        <table className="table">
          <thead><tr><th>지시번호</th><th>제품</th><th className="text-right">수량</th><th>완료 예정일</th><th>상태</th><th /></tr></thead>
          <tbody>{rows.map((p) => (
            <tr key={p.id}><td className="font-mono text-xs">{p.order_no}</td><td>{p.material_name}</td><td className="text-right">{fmtQty(p.quantity)} {p.unit}</td><td className="whitespace-nowrap">{fmtDate(p.planned_end)}</td><td>{p.status_label}</td>
              <td className="text-right"><button type="button" className="btn-primary !py-1 text-[12px]" disabled={s.busy} onClick={() => s.save(`/sales/production-orders/${p.id}/link`, { sales_order_id: d.id })}>연결</button></td></tr>
          ))}</tbody>
        </table>
      ) : <Empty>{rows ? '연결할 수 있는 생산지시가 없습니다.' : '불러오는 중…'}</Empty>}
    </Modal>
  )
}

// 홈: 입금 기한이 지났거나 일주일 안인 건, 선적을 기다리는 건
export function DealStrip({ owner }) {
  const [r, setR] = useState(null)
  useEffect(() => { api('/sales/deals', { params: { owner_id: owner } }).then(setR).catch(() => setR(null)) }, [owner])
  if (!r) return null
  const soon = (d) => d.next_due && diffDays(fmtDate(d.next_due.due_date), r.today) <= 7
  const rows = r.rows.filter((d) => soon(d) || d.ship_wait_days > 0 || d.stage === 'new')
  if (!rows.length) return null
  const order = (d) => (d.overdue ? 0 : soon(d) ? 1 : d.ship_wait_days > 0 ? 2 : 3)
  rows.sort((a, b) => order(a) - order(b))
  return (
    <div className="mb-3">
      <Section type="deal" title="수주 진행에서 챙길 것" count={rows.length} action={<Link className="text-[12.5px] text-blue-700 hover:underline" to="/sales/deals">진행 현황 →</Link>}>
        <div className="overflow-x-auto"><table className="table"><tbody>
          {rows.slice(0, 5).map((d) => (
            <tr key={d.id}>
              <td className="font-semibold"><Link className="text-blue-700 hover:underline" to={`/sales/deals/${d.id}`}>{d.customer_name}</Link></td>
              <td className="whitespace-nowrap font-mono text-xs">{d.pi_no ?? d.order_no}</td>
              <td className="whitespace-nowrap"><Badge cls={DEAL_COLOR[d.stage]}>{d.stage_label}</Badge></td>
              <td className="whitespace-nowrap">{soon(d) ? <Due d={d} /> : d.ship_wait_days > 0 ? `선적 대기 ${d.ship_wait_days}일째` : 'PI 를 발행하세요'}</td>
              <td className="whitespace-nowrap text-right">{money(d.total, d.currency)}</td>
            </tr>
          ))}
        </tbody></table></div>
      </Section>
    </div>
  )
}
