// 날짜·시각은 이 파일에서만 다룬다 (docs/11 규칙, docs/13 시간대).
// - 서버가 주는 시각은 시간대가 붙은 UTC(+00:00) → 화면에는 늘 한국 시각으로 보여 준다 (PC 시간대와 무관)
// - 날짜(YYYY-MM-DD)는 시간대가 없는 값이라 문자열로 계산한다
const TZ = 'Asia/Seoul'
const DAY = 86_400_000

const dayFmt = new Intl.DateTimeFormat('sv-SE', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' })
const inputFmt = new Intl.DateTimeFormat('sv-SE', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
const longFmt = new Intl.DateTimeFormat('ko-KR', { timeZone: TZ, year: 'numeric', month: 'long', day: 'numeric', weekday: 'short' })
const dtFmt = new Intl.DateTimeFormat('ko-KR', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false })
const sfFmt = new Intl.DateTimeFormat('ko-KR', { timeZone: TZ, year: 'numeric', month: 'numeric', day: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true })
const hmFmt = new Intl.DateTimeFormat('ko-KR', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false })

// ---------- 지금 ----------
export const nowMs = () => Date.now()
export const nowIso = () => new Date().toISOString()
export const todayStr = () => dayFmt.format(new Date())
export const thisMonth = () => todayStr().slice(0, 7)
export const thisYear = () => Number(todayStr().slice(0, 4))
export const todayLong = () => longFmt.format(new Date())

// ---------- 서버 시각(ISO) → 한국 시각 글자 ----------
export const fmtDateTime = (v) => (v ? dtFmt.format(new Date(v)) : '')
export const fmtDateTimeSf = (v) => (v ? sfFmt.format(new Date(v)) : '') // 2022. 1. 13. 오전 9:38 (Salesforce 목록과 같은 모양)
export const fmtDateSf = (d) => (d ? `${d.slice(0, 10).split('-').map(Number).join('. ')}.` : '') // 날짜 글자 2022-09-19 → 2022. 9. 19.
export const timeMs = (v) => Date.parse(v) // 정렬용
export const fmtTime = (v) => (v ? hmFmt.format(new Date(v)) : '')
// 날짜만: 시각이면 한국 날짜로 바꾸고, 날짜 글자면 그대로
export const kstDate = (v) => {
  if (!v) return ''
  const s = String(v)
  return s.length > 10 ? dayFmt.format(new Date(s)) : s
}

// 입력 칸(datetime-local, 한국 시각) ↔ 서버 시각
export const toKstInput = (iso) => (iso ? inputFmt.format(new Date(iso)).replace(' ', 'T') : '')
export const fromKstInput = (s) => (s ? `${s.slice(0, 16)}:00+09:00` : null)

// ---------- 날짜 글자(YYYY-MM-DD) 계산 ----------
const toMs = (s) => Date.UTC(Number(s.slice(0, 4)), Number(s.slice(5, 7)) - 1, Number(s.slice(8, 10)))
const toStr = (ms) => new Date(ms).toISOString().slice(0, 10)

export const shiftDays = (s, n) => toStr(toMs(s) + n * DAY)
export const addDays = (n) => shiftDays(todayStr(), n)
export const diffDays = (a, b) => Math.round((toMs(a) - toMs(b)) / DAY)
export const weekday = (s) => new Date(toMs(s)).getUTCDay() // 0=일
export const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']
export const mondayOf = (s) => shiftDays(s, -((weekday(s) + 6) % 7))
export const sundayOf = (s) => shiftDays(s, -weekday(s))

// 달(YYYY-MM) 계산
export const shiftMonth = (ym, n) => {
  const t = Number(ym.slice(0, 4)) * 12 + Number(ym.slice(5, 7)) - 1 + n
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`
}
export const monthStart = (ym) => `${ym.slice(0, 7)}-01`
export const monthEnd = (ym) => shiftDays(monthStart(shiftMonth(ym, 1)), -1)
export const quarterStart = (ym) => `${ym.slice(0, 4)}-${String(Math.floor((Number(ym.slice(5, 7)) - 1) / 3) * 3 + 1).padStart(2, '0')}-01`
export const quarterEnd = (ym) => monthEnd(shiftMonth(quarterStart(ym), 2))
