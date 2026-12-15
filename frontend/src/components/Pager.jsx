import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { exportTable, findTable, pageTitle } from './tableExcel'

export const PAGE_SIZE = 10

// 화면 상태 기억 (탭을 닫으면 사라짐). 저장이 막혀 있어도 화면은 동작
export const remember = {
  get(k) {
    try { return sessionStorage.getItem(k) } catch { return null }
  },
  set(k, v) {
    try { sessionStorage.setItem(k, typeof v === 'string' ? v : JSON.stringify(v)) } catch { /* 무시 */ }
  },
  json(k, fallback) {
    try { return JSON.parse(sessionStorage.getItem(k)) ?? fallback } catch { return fallback }
  },
}

// 목록을 10건씩 나눠 보여주기 위한 훅. 목록이 크게 바뀌면(조회 조건 변경 등) 1페이지로, 한두 건 바뀌면(삭제 등) 현재 페이지 유지.
// key 를 주면 보던 페이지를 기억해, 상세 화면에 갔다가 뒤로 와도 그 페이지를 보여준다.
export function usePaged(rows, size = PAGE_SIZE, key = null) {
  const list = rows ?? []
  const [page, setPageState] = useState(() => (key && Number(remember.get(`page:${key}`))) || 1)
  const [all, setAll] = useState(false) // 엑셀로 내려받는 동안 잠깐 전부 펼침
  const prevLen = useRef(list.length)
  const pages = Math.max(1, Math.ceil(list.length / size))
  const setPage = (p) => {
    setPageState(p)
    if (key) remember.set(`page:${key}`, p)
  }

  useEffect(() => {
    // 처음 불러올 때(0건 → n건)는 기억한 페이지 유지
    if (prevLen.current > 0 && Math.abs(list.length - prevLen.current) > 1) setPage(1)
    prevLen.current = list.length
  }, [list.length])

  const current = Math.min(page, pages)
  return {
    rows: all ? list : list.slice((current - 1) * size, current * size),
    all,
    setAll,
    page: current,
    pages,
    total: list.length,
    size,
    setPage,
    offset: (current - 1) * size,
  }
}

// 페이지 이동 막대: 총 건수 · « ‹ 1 2 3 › »
// excel={false} 이면 엑셀 버튼 숨김 (선택 창 등), excel="이름" 이면 파일 이름 지정
// 엑셀 버튼은 화면 제목줄 오른쪽 위에 놓는다 (제목줄을 못 찾거나 팝업 안이면 이 막대 오른쪽)
function headerSlot(root) {
  const main = root?.closest('main')
  const h1 = main?.querySelector('h1')
  if (!h1 || root.closest('[role=dialog], .fixed')) return null
  // 제목(h1)을 담은 줄: 이 목록과 같은 화면 안에서 h1 쪽 가지의 맨 위
  let row = h1
  while (row.parentElement && !row.parentElement.contains(root)) row = row.parentElement
  if (!row.parentElement) return null
  const s = document.createElement('span')
  s.dataset.excelSlot = ''
  if (row === h1 || !/(^|\s)flex(\s|$)/.test(row.className)) {
    s.className = 'float-right'
    row.before(s)
  } else {
    const branch = [...row.children].find((c) => c.contains(h1))
    s.className = branch.nextSibling ? 'ml-auto mr-2 flex' : 'ml-auto flex'
    branch.after(s)
  }
  return s
}

export default function Pager({ pg, excel = true }) {
  const root = useRef(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [slot, setSlot] = useState(null)
  const shown = !!pg && pg.total > 0 && excel !== false
  useEffect(() => {
    if (!shown) return
    const s = headerSlot(root.current)
    setSlot(s)
    return () => { s?.remove(); setSlot(null) }
  }, [shown])
  // 전부 펼친 화면이 그려진 뒤 표를 읽고 다시 페이지로 되돌림
  useEffect(() => {
    if (!busy || !pg?.all) return
    const t = setTimeout(() => {
      const table = findTable(root.current)
      const title = typeof excel === 'string' ? excel : pageTitle(root.current)
      let job
      try {
        if (!table) throw new Error('내려받을 표가 없습니다.')
        job = exportTable(table, title)
      } catch (e) {
        job = Promise.reject(e)
      }
      pg.setAll(false)
      job.catch((e) => setErr(e.message)).finally(() => setBusy(false))
    }, 50)
    return () => clearTimeout(t)
  }, [busy, pg?.all])
  if (!pg || pg.total === 0) return null
  const { page, pages, total, setPage, offset } = pg
  const rows = pg.all ? [] : pg.rows
  const download = () => { setErr(''); setBusy(true); pg.setAll(true) }
  const start = Math.max(1, Math.min(page - 2, pages - 4))
  const nums = Array.from({ length: Math.min(5, pages) }, (_, i) => start + i)
  const xlButton = (
    <button type="button" className="btn-secondary xl-download whitespace-nowrap" disabled={busy} onClick={download}
      title={`조회된 ${total.toLocaleString()}건 전체를 엑셀로 내려받기 (지금 탭·검색 조건 그대로)`}>
      {busy ? '엑셀 만드는 중…' : '엑셀 다운로드'}
    </button>
  )
  const btn = 'flex h-7 min-w-[28px] items-center justify-center rounded-md px-1.5 text-[12.5px] font-semibold transition disabled:opacity-40 disabled:cursor-not-allowed'

  return (
    <div ref={root} className="flex flex-wrap items-center justify-between gap-2 border-t px-3.5 py-2" style={{ borderColor: 'var(--border)' }}>
      <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
        총 <b className="font-mono" style={{ color: 'var(--text)' }}>{total.toLocaleString()}</b>건
        {pages > 1 && !pg.all && <span className="ml-1.5 font-mono">({offset + 1}–{offset + rows.length})</span>}
        {err && <span className="ml-2 text-red-600">엑셀: {err}</span>}
      </span>
      <div className="ml-auto flex items-center gap-3">
      {pages > 1 && (
        <div className="flex items-center gap-1">
          <button type="button" className={`${btn} hover:bg-[#E3E8EE]`} disabled={page === 1} onClick={() => setPage(1)} title="처음">«</button>
          <button type="button" className={`${btn} hover:bg-[#E3E8EE]`} disabled={page === 1} onClick={() => setPage(page - 1)} title="이전">‹</button>
          {nums.map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => setPage(n)}
              className={`${btn} font-mono ${n === page ? 'bg-accent-600 text-white' : 'hover:bg-[#E3E8EE]'}`}
            >
              {n}
            </button>
          ))}
          <button type="button" className={`${btn} hover:bg-[#E3E8EE]`} disabled={page === pages} onClick={() => setPage(page + 1)} title="다음">›</button>
          <button type="button" className={`${btn} hover:bg-[#E3E8EE]`} disabled={page === pages} onClick={() => setPage(pages)} title="마지막">»</button>
        </div>
      )}
      {excel !== false && !slot && xlButton}
      </div>
      {slot && createPortal(xlButton, slot)}
    </div>
  )
}
