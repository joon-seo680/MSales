import { useEffect, useState } from 'react'
import { CURRENCIES, api, fmtMoney } from '../api'
import { useAuth } from '../auth'
import Icon from '../components/Icon'
import { remember } from '../components/Pager'
import { kstDate } from '../time'

export { addDays, todayStr } from '../time'

// M.SALES 공용: 기준값(단계·종류·담당자), 개체 아이콘·색, 금액 표시, 화면 머리, 단계 표시줄

let metaCache = null
export function useMeta() {
  const [meta, setMeta] = useState(metaCache)
  useEffect(() => {
    if (!metaCache) api('/sales/meta').then((m) => { metaCache = m; setMeta(m) }).catch(() => {})
  }, [])
  return meta
}

export const OBJ = {
  account: { label: '거래처', icon: 'building', color: '#7f56d9' },
  contact: { label: '연락처', icon: 'contact', color: '#2e9e8f' },
  opportunity: { label: '영업기회', icon: 'target', color: '#d9822b' },
  product: { label: '제품', icon: 'cube', color: '#5b6bd6' },
  lead: { label: '리드', icon: 'users', color: '#e0679a' },
  forecast: { label: '분석', icon: 'chart', color: '#0f8b8d' },
  case: { label: '고객 문의', icon: 'inbox', color: '#c2410c' },
  import: { label: '도구', icon: 'layers', color: '#475569' },
  quote: { label: '견적', icon: 'doc', color: '#2f6fa8' },
  order: { label: '수주', icon: 'clipboard', color: '#1f8a5f' },
  deal: { label: '수주 진행', icon: 'columns', color: '#b45309' },
  activity: { label: '활동', icon: 'list', color: '#2e9e8f' },
  event: { label: '캘린더', icon: 'calendar', color: '#7f56d9' },
  project: { label: '프로젝트', icon: 'layers', color: '#0f8b8d' },
  post: { label: '글·그룹', icon: 'users', color: '#2f6fa8' },
  search: { label: '검색', icon: 'search', color: '#475569' },
  file: { label: '파일', icon: 'doc', color: '#475569' },
  setting: { label: '관리', icon: 'cog', color: '#475569' },
}

export const KIND = {
  call: { icon: 'phone', color: '#2e9e8f' },
  meeting: { icon: 'calendar', color: '#7f56d9' },
  email: { icon: 'mail', color: '#2f6fa8' },
  note: { icon: 'pencil', color: '#8994a3' },
  task: { icon: 'check', color: '#1f8a5f' },
}

export const STAGE_COLOR = {
  prospecting: 'bg-slate-100 text-slate-700', proposal: 'bg-sky-100 text-sky-800', quote: 'bg-indigo-100 text-indigo-800',
  negotiation: 'bg-amber-100 text-amber-800', won: 'bg-green-100 text-green-800', lost: 'bg-red-100 text-red-700',
}

export const StageBadge = ({ o }) => (
  <span className={`whitespace-nowrap rounded px-1.5 py-0.5 text-xs ${STAGE_COLOR[o.stage] ?? ''}`}>{o.stage_label}</span>
)

// 금액: 원화는 '원', 외화는 통화 코드
export const money = (v, cur = 'KRW') => (cur === 'KRW' ? `${fmtMoney(v, cur)}원` : `${fmtMoney(v, cur)} ${cur}`)
// 통화 순서는 늘 같게 (원화 먼저)
export const moneyList = (m) => Object.entries(m ?? {}).filter(([, v]) => v)
  .sort(([a], [b]) => (CURRENCIES.indexOf(a) + 1 || 99) - (CURRENCIES.indexOf(b) + 1 || 99))
// 통화별 합계 {KRW: 1, USD: 2} → "1원 · 2 USD"
export const moneys = (m) => {
  const e = moneyList(m)
  return e.length ? e.map(([c, v]) => money(v, c)).join(' · ') : '-'
}

// 전화번호: 휴대폰에서 누르면 바로 전화
export const Tel = ({ n }) => (n ? <a className="whitespace-nowrap text-blue-700 hover:underline" href={`tel:${String(n).replace(/[^0-9+]/g, '')}`}>{n}</a> : null)
export const fmtDate = kstDate // 날짜는 그대로, 시각이면 한국 날짜로

// 전역 검색의 '모두 보기'로 들어오면(?q=…) 그 검색어로 전체에서 찾는다 (담당·상태 거르기는 풀고 시작)
export const urlQ = () => new URLSearchParams(window.location.search).get('q') ?? ''

// 담당자 거르기: 영업 담당자는 처음에 '내 것', 관리자는 '전체'. 화면마다 기억 (탭을 닫으면 처음으로)
export function useOwnerFilter(key) {
  const { user } = useAuth()
  const init = user.role === 'sales' ? String(user.id) : ''
  const [owner, setOwnerState] = useState(() => (urlQ() ? '' : remember.get(`sales-owner:${key}`) ?? init))
  const setOwner = (v) => { remember.set(`sales-owner:${key}`, v); setOwnerState(v) }
  return [owner, setOwner]
}

// 담당자 목록 = 역할이 영업인 사람만 ('내 것'도 영업만). 예전에 관리자 등이 담당이던 자료는 그 값을 그대로 보여 줌
export function OwnerSelect({ value, onChange, meta, className = 'input', blank = '전체 담당자' }) {
  const { user } = useAuth()
  const mine = user.role === 'sales'
  return (
    <select className={className} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{blank}</option>
      {mine && <option value={String(user.id)}>내 것</option>}
      <OwnerOptions meta={meta} value={value} skip={mine ? user.id : null} />
    </select>
  )
}

export function OwnerOptions({ meta, value, skip = null }) {
  const owners = (meta?.owners ?? []).filter((o) => o.id !== skip)
  const v = value == null ? '' : String(value)
  const other = v && String(skip) !== v && !owners.some((o) => String(o.id) === v)
  return (
    <>
      {owners.map((o) => <option key={o.id} value={String(o.id)}>{o.name}</option>)}
      {other && <option value={v}>예전 담당자 (영업 아님)</option>}
    </>
  )
}

export const ObjIcon = ({ type, size = 36 }) => (
  <span className="flex flex-none items-center justify-center rounded-md text-white" style={{ background: OBJ[type].color, width: size, height: size }}>
    <Icon name={OBJ[type].icon} className={size > 30 ? 'h-5 w-5' : 'h-4 w-4'} />
  </span>
)

// 목록 화면 머리: 아이콘 · 개체 이름 · 목록 이름 · 오른쪽 버튼
export function ListHeader({ type, title, children }) {
  return (
    <div className="card mb-3 flex flex-wrap items-center gap-3 px-4 py-3.5">
      <ObjIcon type={type} />
      <div className="min-w-0 leading-tight">
        <div className="text-[12px] font-medium" style={{ color: 'var(--text-muted)' }}>{OBJ[type].label}</div>
        <h1 className="text-[18px] font-bold">{title}</h1>
      </div>
      <div className="ml-auto flex flex-wrap gap-2">{children}</div>
    </div>
  )
}

// 레코드(상세) 화면 머리: 아이콘 · 이름 · 버튼, 아래 줄에 주요 항목
export function RecordHeader({ type, title, sub, fields = [], children }) {
  return (
    <div className="card mb-3 px-4 py-3.5">
      <div className="flex flex-wrap items-center gap-3">
        <ObjIcon type={type} />
        <div className="min-w-0 leading-tight">
          <div className="text-[12px] font-medium" style={{ color: 'var(--text-muted)' }}>{OBJ[type].label}{sub ? <> · {sub}</> : null}</div>
          <h1 className="break-words text-[19px] font-bold leading-snug">{title}</h1>
        </div>
        <div className="ml-auto flex flex-wrap gap-2">{children}</div>
      </div>
      {fields.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-x-6 gap-y-2 border-t pt-3 sm:gap-x-10" style={{ borderColor: 'var(--border)' }}>
          {fields.map((f) => (
            <div key={f.label} className="min-w-0 leading-snug">
              <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{f.label}</div>
              <div className="text-[13.5px] font-medium">{f.value || '-'}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// 관련 목록 묶음 (카드 + 머리)
export function Section({ type, title, count, action, children }) {
  return (
    <div className="card p-0">
      <div className="flex items-center gap-2 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
        {type && <ObjIcon type={type} size={24} />}
        <h3 className="text-[14px] font-bold">{title}{count !== undefined && <span className="ml-1 font-medium" style={{ color: 'var(--text-faint)' }}>({count})</span>}</h3>
        <div className="ml-auto">{action}</div>
      </div>
      {children}
    </div>
  )
}

export const Empty = ({ children }) => (
  <div className="px-4 py-6 text-center text-[12.5px]" style={{ color: 'var(--text-faint)' }}>{children}</div>
)

// 상세 항목 (2열 격자 안에서)
export function Field({ label, children, wide }) {
  return (
    <div className={`border-b pb-2 ${wide ? 'col-span-2' : ''}`} style={{ borderColor: 'var(--border)' }}>
      <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{label}</div>
      <div className="min-h-[20px] whitespace-pre-wrap break-words text-[13.5px]">{children || '-'}</div>
    </div>
  )
}

// 탭 (상세 화면 안)
export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="flex gap-1 border-b px-2" style={{ borderColor: 'var(--border)' }}>
      {tabs.map(([k, label]) => (
        <button key={k} type="button" onClick={() => onChange(k)}
          className={`-mb-px border-b-[3px] px-3 py-2.5 text-[13.5px] ${value === k ? 'font-semibold text-slate-900' : 'border-transparent text-slate-500 hover:text-slate-800'}`}
          style={value === k ? { borderColor: 'var(--info)' } : undefined}>
          {label}
        </button>
      ))}
    </div>
  )
}

// 단계 표시줄: 지난 단계는 채움, 현재 단계 강조, 수주는 초록·실주는 빨강. 단계를 누르면 onPick
export function StagePath({ stages, stage, onPick, busy }) {
  const open = stages.filter((s) => !s.closed)
  const closed = stage === 'won' || stage === 'lost'
  const idx = open.findIndex((s) => s.key === stage)
  const cells = [...open, { key: closed ? stage : 'closed', label: closed ? stages.find((s) => s.key === stage)?.label : '종료' }]
  return (
    <div className="flex w-full overflow-hidden rounded-full border" style={{ borderColor: 'var(--border)' }}>
      {cells.map((s, i) => {
        const isLast = i === cells.length - 1
        const done = closed ? stage === 'won' || !isLast : i < idx
        const current = closed ? isLast : i === idx
        let bg = '#f1f4f7'
        let fg = '#5b6675'
        if (done) { bg = '#d7e6f3'; fg = '#2f6fa8' }
        if (current) { bg = stage === 'won' ? 'var(--ok)' : stage === 'lost' ? 'var(--danger)' : 'var(--info)'; fg = '#fff' }
        if (closed && stage === 'lost' && !isLast) { bg = '#f1f4f7'; fg = '#8994a3' }
        return (
          <button key={s.key} type="button" disabled={busy || !onPick || (isLast && !closed)}
            onClick={() => onPick?.(s.key)}
            title={isLast && !closed ? '수주·실주는 [종료 처리]로' : `${s.label}(으)로 바꾸기`}
            className={`flex min-w-0 flex-1 items-center justify-center gap-1 px-2 py-2 text-[12.5px] font-semibold transition ${i ? 'border-l border-white' : ''} ${onPick && !(isLast && !closed) ? 'hover:brightness-95' : ''}`}
            style={{ background: bg, color: fg }}>
            {done && !current && <Icon name="check" className="h-3.5 w-3.5 flex-none" />}
            <span className="truncate">{s.label}</span>
          </button>
        )
      })}
    </div>
  )
}

// 실주 사유 묻기 (취소하면 null)
export const askLostReason = () => {
  const r = window.prompt('실주 사유를 적어 주세요 (예: 가격, 경쟁사 선정, 일정 취소)')
  return r && r.trim() ? r.trim() : null
}

// 거래처 고르기용 목록 (이름순, 사용 중인 것)
export function useAccountOptions() {
  const [rows, setRows] = useState([])
  useEffect(() => { api('/sales/accounts').then((r) => setRows(r.map((a) => ({ id: a.id, name: a.name, is_foreign: a.is_foreign, currency: a.currency })))).catch(() => {}) }, [])
  return rows
}

// 견적·수주 상태 색
export const QUOTE_COLOR = { draft: 'bg-slate-100 text-slate-700', sent: 'bg-blue-100 text-blue-800', accepted: 'bg-green-100 text-green-800', rejected: 'bg-red-100 text-red-700' }
export const DEAL_COLOR = { new: 'bg-slate-100 text-slate-700', pi: 'bg-sky-100 text-sky-800', ordered: 'bg-amber-100 text-amber-800',
  produced: 'bg-orange-100 text-orange-800', shipped: 'bg-indigo-100 text-indigo-800', done: 'bg-green-100 text-green-800', cancelled: 'bg-slate-200 text-slate-500' }
export const Badge = ({ cls, children }) => <span className={`whitespace-nowrap rounded px-1.5 py-0.5 text-[11.5px] font-medium ${cls}`}>{children}</span>
const APPROVAL_COLOR = { pending: 'bg-amber-100 text-amber-800', approved: 'bg-green-100 text-green-800', rejected: 'bg-red-100 text-red-700' }
export const QuoteBadge = ({ q }) => {
  const open = q.status === 'draft' || q.status === 'sent'
  return (
    <>
      <Badge cls={QUOTE_COLOR[q.status]}>{q.status_label}</Badge>
      {q.expired && <> <Badge cls="bg-amber-100 text-amber-800">유효기간 지남</Badge></>}
      {open && q.needs_approval && (q.approval_status && (q.approval_status !== 'approved' || q.approval_ok)
        ? <> <Badge cls={APPROVAL_COLOR[q.approval_status]}>할인 {q.approval_label}</Badge></>
        : !q.approval_ok && <> <Badge cls="bg-orange-100 text-orange-800">할인 승인 필요</Badge></>)}
    </>
  )
}
// 수주 상태: 진행 중이면 수주 진행 단계(PI·생산·선적·입금)를 그대로 보여 준다
export const OrderBadge = ({ o }) => (
  o.status === 'open'
    ? <><Badge cls={DEAL_COLOR[o.deal?.stage] ?? DEAL_COLOR.new}>{o.deal?.stage_label ?? o.status_label}</Badge>
      {o.overdue && <> <Badge cls="bg-red-100 text-red-700">납기 지남</Badge></>}
      {o.deal?.overdue && <> <Badge cls="bg-red-100 text-red-700">입금 지남</Badge></>}</>
    : <Badge cls={o.status === 'closed' ? 'bg-green-100 text-green-800' : 'bg-slate-200 text-slate-500'}>{o.status_label}</Badge>
)

// 목록 위 둥근 단추 (거르기)
export const Pills = ({ tabs, value, onChange }) => (
  <div className="flex flex-wrap gap-1">
    {tabs.map(([k, v, n]) => (
      <button key={k} type="button" onClick={() => onChange(k)}
        className={`rounded-full px-3 py-1 text-[12.5px] ${value === k ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>
        {v}{n !== undefined && <b className="ml-1">{n}</b>}
      </button>
    ))}
  </div>
)

// 상세 화면 오른쪽 '항목 값' 목록
export const Facts = ({ rows }) => (
  <dl className="space-y-2 px-4 py-3 text-[13px]">
    {rows.map(([k, v]) => (
      <div key={k} className="flex gap-3"><dt className="w-20 shrink-0 text-slate-500">{k}</dt><dd className="min-w-0 break-words">{v || '-'}</dd></div>
    ))}
  </dl>
)

export const Loading = ({ error }) => (error ? <p className="text-sm text-red-600">{error}</p> : <div className="p-4 text-slate-500">불러오는 중…</div>)
