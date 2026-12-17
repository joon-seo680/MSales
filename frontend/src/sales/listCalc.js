// 목록 화면(리드·계정)의 검색·거르기·정렬 계산. 목록을 한 번에 다 받아 오므로(최대 5,000건) 화면에서 바로 계산한다.
// 열 정의(columns)의 type: date 기간 | text 일부 글자 | pick 목록에서 고르기.
// text()=화면 글자, sort()=정렬 값 (비면 늘 맨 뒤), day()=날짜 열의 YYYY-MM-DD
export const NONE = '\u0000' // 고르기의 '(비어 있음)'

export const low = (v) => String(v ?? '').toLowerCase()
const coll = new Intl.Collator('ko', { numeric: true, sensitivity: 'base' })

// 고르기·자동완성에 쓸 값 (많은 순)
export function choices(rows, col) {
  const n = new Map()
  rows.forEach((r) => { const v = col.text(r) || NONE; n.set(v, (n.get(v) ?? 0) + 1) })
  return [...n].sort((a, b) => (a[0] === NONE) - (b[0] === NONE) || b[1] - a[1] || coll.compare(a[0], b[0]))
}

// 소유자 별칭. Salesforce 목록처럼 성을 뺀 이름: John Doe → John, 홍길동 → 길동
export const aliasOf = (name) => {
  const n = String(name ?? '').trim()
  return /^[가-힣]{3,4}$/.test(n) ? n.slice(1) : n.split(' ')[0]
}

export const isOn = (v) => (v && typeof v === 'object' ? !!(v.from || v.to) : !!String(v ?? '').trim())

function pass(col, r, v) {
  if (col.type === 'date') {
    const d = col.day(r)
    return !!d && (!v.from || d >= v.from) && (!v.to || d <= v.to)
  }
  if (col.type === 'pick') return (col.text(r) || NONE) === v
  const s = low(v).trim()
  if (col.key === 'country' && r.country_terms) { // USA·canada 로 적어도 미국·캐나다를 찾는다. 짧은 약자(us)는 낱말이 같을 때만
    const t = low(r.country_terms).split(', ')
    if (s.length < 4 ? t.includes(s) : t.some((x) => x.includes(s))) return true
  }
  return low(col.text(r)).includes(s)
}

// 띄어 쓴 낱말은 모두 들어 있어야 한다 (예: canada 전시회)
export function filterRows(columns, rows, hay, q, filters) {
  // 화면 모양대로 적은 날짜(2022. 1. 13.)는 한 낱말(2022-01-13)로
  const iso = low(q).replace(/(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\b\.?/g, (_, y, m, d) => `${y}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`)
  const words = iso.split(/\s+/).filter(Boolean)
  const on = columns.filter((c) => isOn(filters[c.key]))
  if (!words.length && !on.length) return rows
  return rows.filter((r) => words.every((w) => hay.get(r).includes(w)) && on.every((c) => pass(c, r, filters[c.key])))
}

// sort: { key, dir: 'asc' | 'desc' } 또는 null(서버가 준 순서). 값이 같으면 원래 순서를 지킨다
export function sortRows(columns, rows, sort) {
  const col = sort && columns.find((c) => c.key === sort.key)
  if (!col) return rows
  const val = col.sort ?? ((r) => (col.text(r) ?? '').trim())
  const sign = sort.dir === 'desc' ? -1 : 1
  return rows.map((r) => [val(r), r]).sort(([a], [b]) => {
    const ea = a === '' || Number.isNaN(a)
    const eb = b === '' || Number.isNaN(b)
    if (ea || eb) return ea - eb
    return sign * (typeof a === 'number' ? a - b : coll.compare(a, b))
  }).map(([, r]) => r)
}

// 검색에 쓸 글자: 주어진 열 + 화면에 없는 값(extra). 날짜는 2022. 1. 13. 과 2022-01-13 둘 다 된다
export const textOf = (columns, r, extra = []) => [...columns.flatMap((c) => [c.text(r), c.day?.(r)]), ...extra].map(low).join('\n')
