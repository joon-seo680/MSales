// 화면의 표(<table>)를 그대로 읽어 엑셀용 [제목, 열, 줄]로 만든다.
// 합친 칸(rowSpan)은 줄마다 값을 채워 엑셀에서 거르기·정렬이 되게 하고, 버튼·체크 칸은 뺀다.
import { downloadPost } from '../api'

const ACTIONS = new Set(['삭제', '수정', '취소', '확인', '열기', '보기', '선택', '저장', '넣기', '반영', '무시', '복사', '편집', '추가', '×', '✕', '되돌리기', '복구', '바꾸기', '이름변경', '사용중지', '수불이력', '올리기'])
const BLOCK = new Set(['DIV', 'P', 'LI', 'BR', 'TR', 'UL', 'OL', 'TABLE'])

function textOf(el) {
  const out = []
  let cur = ''
  const flush = () => { if (cur.trim()) out.push(cur.replace(/\s+/g, ' ').trim()); cur = '' }
  const walk = (n) => {
    if (n.nodeType === 3) { cur += n.nodeValue; return }
    if (n.nodeType !== 1) return
    const tag = n.tagName
    if (tag === 'SVG' || tag === 'svg' || tag === 'SCRIPT' || tag === 'STYLE' || n.dataset?.noexport != null) return
    if (tag === 'INPUT') {
      if (n.type === 'checkbox' || n.type === 'radio') return
      if (n.type !== 'hidden' && n.type !== 'file') cur += ` ${n.value} `
      return
    }
    if (tag === 'SELECT') { cur += ` ${n.selectedOptions?.[0]?.text ?? ''} `; return }
    if (tag === 'TEXTAREA') { cur += ` ${n.value} `; return }
    // 작업 버튼(사용중지·바꾸기 등)은 빼고, 글자처럼 보이는 버튼(번호 클릭 등)만 남김
    if (tag === 'BUTTON' && (ACTIONS.has(n.textContent.trim()) || n.className.split(/\s+/).some((c) => c.startsWith('btn-')))) return
    const block = BLOCK.has(tag)
    if (block) flush()
    for (const c of n.childNodes) walk(c)
    if (block) flush()
  }
  walk(el)
  flush()
  return out.join(' / ')
}

function toValue(s) {
  let t = s.trim()
  // 화면 일시 "2026. 11. 11. 오후 12:31:06" → "2026-11-11 12:31:06"
  const dt = t.match(/^(\d{4})\. (\d{1,2})\. (\d{1,2})\.(?: (오전|오후) (\d{1,2}):(\d{2})(?::(\d{2}))?)?$/)
  if (dt) {
    const [, y, mo, d, ap, h, mi, se] = dt
    const p2 = (x) => String(x).padStart(2, '0')
    t = `${y}-${p2(mo)}-${p2(d)}`
    if (ap) t += ` ${p2((Number(h) % 12) + (ap === '오후' ? 12 : 0))}:${mi}${se ? `:${se}` : ''}`
    return t
  }
  if (/^-?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$/.test(t) && !/^-?0\d/.test(t) && t.replace(/[^\d]/g, '').length <= 15) return Number(t.replace(/,/g, ''))
  return t
}

function grid(rows, repeatColSpan) {
  const g = []
  rows.forEach((tr, r) => {
    g[r] = g[r] || []
    let c = 0
    for (const td of tr.cells) {
      while (g[r][c] !== undefined) c++
      const v = textOf(td)
      const rs = Math.max(1, td.rowSpan || 1)
      const cs = Math.max(1, td.colSpan || 1)
      for (let i = 0; i < rs && r + i < rows.length; i++) {
        g[r + i] = g[r + i] || []
        for (let j = 0; j < cs; j++) g[r + i][c + j] = j === 0 || repeatColSpan ? v : ''
      }
      c += cs
    }
  })
  return g
}

// Pager 위쪽(같은 카드 안)의 표를 찾는다. 표 안의 표(펼친 상세)는 제외
export function findTable(anchor) {
  let el = anchor?.parentElement
  for (let i = 0; el && i < 5; i++, el = el.parentElement) {
    const ts = [...el.querySelectorAll('table')].filter((t) => !t.parentElement.closest('table')
      && (t.compareDocumentPosition(anchor) & Node.DOCUMENT_POSITION_FOLLOWING))
    if (ts.length) return ts[ts.length - 1]
  }
  return null
}

// 파일 이름: 화면 제목 + 선택된 탭
export function pageTitle(anchor) {
  const main = anchor?.closest('main') ?? document
  const h1 = main.querySelector('h1')?.textContent.trim() || '목록'
  const tabs = [...main.querySelectorAll('button')].filter((b) => {
    if (b.closest('[role=dialog], .fixed, table, form') || b.parentElement?.querySelector(':scope > h1')) return false
    if (/^\+/.test(b.textContent.trim())) return false
    const cls = b.className || ''
    if (/border-b-2/.test(cls) && /font-semibold/.test(cls)) return true
    if (/\bbtn-primary\b/.test(cls) && b.parentElement) {
      const sib = [...b.parentElement.children].filter((x) => x.tagName === 'BUTTON' && /\bbtn-secondary\b/.test(x.className))
      return sib.length >= 1
    }
    return false
  }).map((b) => b.textContent.replace(/\(\s*[\d,]+\s*\)|\d+\s*건/g, '').trim()).filter(Boolean)
  return [h1, ...tabs].join('_')
}

export function readTable(table) {
  const headRows = table.tHead ? [...table.tHead.rows] : []
  const bodyRows = [...table.rows].filter((tr) => !headRows.includes(tr) && tr.closest('table') === table
    && !(tr.cells.length === 1 && tr.cells[0].colSpan > 1))
  const hg = grid(headRows, true)
  const n = Math.max(0, ...hg.map((r) => r.length), ...grid(bodyRows, false).map((r) => r.length))
  const labels = Array.from({ length: n }, (_, c) => [...new Set(hg.map((r) => r[c]).filter(Boolean))].join(' '))
  const body = grid(bodyRows, false)
  const keep = labels.map((l) => l !== '') // 제목 없는 칸 = 작업 버튼 칸
  const cols = []
  const head = hg.map(() => []) // 머리글이 여러 줄이면 줄마다 (엑셀에서 화면처럼 합친 칸으로)
  const rows = body.map(() => [])
  const pushHead = (c, suffix = '') => hg.forEach((r, i) => head[i].push(i === hg.length - 1 && suffix ? `${r[c] ?? ''} ${suffix}`.trim() : (r[c] ?? '')))
  labels.forEach((l, c) => {
    if (!keep[c]) return
    const vals = body.map((r) => (r[c] ?? '').trim())
    // "1,000 EA" 처럼 수량+단위인 칸은 숫자 칸과 단위 칸으로 나눔 (엑셀에서 합계가 되게)
    const m = vals.map((v) => v.match(QTY_UNIT))
    const split = vals.some((v, i) => v && m[i]?.[2]) && vals.every((v, i) => !v || v === '-' || m[i])
    // "USD 3,248" 처럼 통화+금액인 칸은 통화 칸과 금액 칸으로 나눔
    const cm = vals.map((v) => v.match(CUR_AMT))
    const csplit = !split && vals.some((v, i) => v && cm[i]?.[1]) && vals.every((v, i) => !v || v === '-' || cm[i])
    if (csplit) { cols.push(`${l} 통화`); pushHead(c, '통화') }
    cols.push(l)
    pushHead(c)
    if (split) { cols.push(`${l} 단위`); pushHead(c, '단위') }
    vals.forEach((v, i) => {
      if (split) rows[i].push(m[i] ? toValue(m[i][1]) : v, m[i]?.[2] ?? '')
      else if (csplit) rows[i].push(cm[i]?.[1] ?? '', cm[i] ? toValue(cm[i][2]) : v)
      else rows[i].push(toValue(v))
    })
  })
  return { columns: cols, rows, head: head.length > 1 ? head : null }
}

const CUR_AMT = /^(?:([A-Z]{3}|₩|\$|€|¥)\s?)?(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)$/
const QTY_UNIT = /^(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)(?:\s+([A-Za-z]{1,6}|[가-힣]{1,3}))?$/

export async function exportTable(table, title) {
  const { columns, rows, head } = readTable(table)
  if (!rows.length) throw new Error('내려받을 내용이 없습니다.')
  await downloadPost('/export/table', { title, columns, rows, head })
}
