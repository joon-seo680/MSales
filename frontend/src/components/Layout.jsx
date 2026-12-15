import { useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { ROLES } from '../api'
import Icon from './Icon'
import UpdateNotice from './UpdateNotice'
import { todayLong } from '../time'

// 메뉴·이름은 sales/SalesLayout.jsx 가 넘긴다 (main 의 M.MFG 메뉴는 여기 없음)

// 펼친 메뉴 그룹 기억 (이 브라우저만). 저장이 막혀 있어도 메뉴는 동작
const OPEN_KEY = 'erp:menu-open'
const loadOpen = (key) => {
  try { return JSON.parse(localStorage.getItem(key)) } catch { return null }
}
const saveOpen = (key, v) => {
  try { localStorage.setItem(key, JSON.stringify(v)) } catch { /* 무시 */ }
}

// 왼쪽 메뉴 고정/접기 (이 브라우저만 기억). 기본은 고정
const PIN_KEY = 'erp:menu-pinned'
const loadPinned = () => {
  try { return localStorage.getItem(PIN_KEY) !== '0' } catch { return true }
}
const savePinned = (v) => {
  try { localStorage.setItem(PIN_KEY, v ? '1' : '0') } catch { /* 무시 */ }
}
const RAIL = 60 // 접혔을 때 폭
const WIDE = 232 // 펼쳤을 때 폭

// 좁은 화면에서 목록 표를 카드처럼 보이게: 각 칸에 머리글 이름(data-label)을 붙여 CSS 가 '이름 값' 으로 보여 줌.
// 입력 칸이 있는 표·옆으로 넓은 집계표는 table-keep 을 붙여 그대로(옆으로 밀어 보기)
function useCardTables(narrow, ref) {
  useEffect(() => {
    const root = ref.current
    if (!narrow || !root) return undefined
    let raf = 0
    const label = () => {
      raf = 0
      root.querySelectorAll('table.table:not(.table-keep)').forEach((t) => {
        const heads = [...(t.tHead?.rows[0]?.cells ?? [])].map((th) => th.textContent.trim())
        ;[...t.tBodies].forEach((tb) => [...tb.rows].forEach((tr) => {
          let i = 0
          ;[...tr.cells].forEach((td) => {
            const name = td.colSpan > 1 ? '' : heads[i] ?? ''
            if (td.dataset.label !== name) td.dataset.label = name
            i += td.colSpan
          })
        }))
      })
    }
    label()
    const mo = new MutationObserver(() => { if (!raf) raf = requestAnimationFrame(label) })
    mo.observe(root, { childList: true, subtree: true })
    return () => { mo.disconnect(); cancelAnimationFrame(raf) }
  }, [narrow])
}

// 휴대폰처럼 좁은 화면: 왼쪽 메뉴는 숨기고 머리줄의 ☰ 단추로 화면 위에 펼침
const NARROW = '(max-width: 767px)'
function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.matchMedia(NARROW).matches)
  useEffect(() => {
    const mq = window.matchMedia(NARROW)
    const on = () => setNarrow(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [])
  return narrow
}

const PinIcon = ({ pinned }) => (
  <svg viewBox="0 0 24 24" fill={pinned ? 'currentColor' : 'none'} stroke="currentColor" strokeWidth="1.6" className="h-4 w-4">
    <path strokeLinecap="round" strokeLinejoin="round" d="M9 3.75h6l-1 5.5 3.5 3.25v1.25h-11V12.5L10 9.25 9 3.75ZM12 13.75V20.5" />
  </svg>
)

const Chevron = ({ open }) => (
  <svg viewBox="0 0 20 20" fill="currentColor" className={`h-4 w-4 flex-none transition-transform ${open ? 'rotate-90' : ''}`}>
    <path fillRule="evenodd" d="M7.2 14.8a.75.75 0 0 1 0-1.06L10.94 10 7.2 6.26a.75.75 0 1 1 1.06-1.06l4.27 4.27a.75.75 0 0 1 0 1.06l-4.27 4.27a.75.75 0 0 1-1.06 0Z" clipRule="evenodd" />
  </svg>
)

export const BrandMark = ({ size = 30, color = 'var(--accent)', mark = 'M' }) => (
  <div
    className="flex flex-none items-center justify-center rounded-lg font-bold text-white"
    style={{ width: size, height: size, background: color, fontSize: size * 0.45 }}
  >
    {mark}
  </div>
)

export default function Layout({ site }) {
  const MENU = site.menu
  const ALL_ITEMS = MENU.flatMap((g) => g.items.map((i) => ({ ...i, group: g.group })))
  const openKey = `${OPEN_KEY}:${site.key}`
  const { user, logout, can } = useAuth()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const current = ALL_ITEMS.find((i) => pathname === i.to || (!i.end && pathname.startsWith(`${i.to}/`)))
  // 그룹 접기·펼치기: 한 번에 한 그룹만 펼침 (다른 그룹을 누르면 앞의 그룹은 접힘)
  const [open, setOpen] = useState(() => loadOpen(openKey) ?? (current && current.group !== MENU[0].group ? [current.group] : site.defaultOpen ?? []))
  const toggle = (g) => setOpen((o) => { const n = o.includes(g) ? [] : [g]; saveOpen(openKey, n); return n })
  useEffect(() => {
    // 다른 그룹의 화면으로 이동하면 그 그룹을 펼쳐서 위치가 보이게
    if (current && current.group !== MENU[0].group && !open.includes(current.group)) { const n = [current.group]; saveOpen(openKey, n); setOpen(n) }
  }, [current?.group])
  // 메뉴 고정/접기: 접힌 상태에서는 아이콘만 보이고, 마우스를 올리면 화면 위로 펼쳐짐
  const narrow = useNarrow()
  const mainRef = useRef(null)
  useCardTables(narrow && site.cardTables, mainRef)
  const [pinnedPref, setPinned] = useState(loadPinned)
  const pinned = pinnedPref && !narrow
  const [hover, setHover] = useState(false)
  const [tip, setTip] = useState(null) // 접힌 메뉴 아이콘 이름표 {label, top}
  const hoverTimer = useRef()
  const wide = pinned || hover
  const togglePin = () => {
    const n = !pinned
    if (narrow) { setHover(false); return }
    savePinned(n)
    setPinned(n)
    setHover(false)
  }
  const onEnter = () => {
    if (pinned) return
    clearTimeout(hoverTimer.current)
    hoverTimer.current = setTimeout(() => { setTip(null); setHover(true) }, 150)
  }
  const expand = () => { clearTimeout(hoverTimer.current); setTip(null); setHover(true) }
  const onLeave = () => {
    clearTimeout(hoverTimer.current)
    hoverTimer.current = setTimeout(() => setHover(false), 200)
    setTip(null)
  }
  useEffect(() => () => clearTimeout(hoverTimer.current), [])
  // 접힌 상태에서 메뉴를 골라 이동하면 펼친 메뉴를 닫음
  useEffect(() => { if (!pinned) setHover(false); setTip(null) }, [pathname])
  const today = todayLong()

  return (
    <div className="flex h-screen">
      {narrow && hover && <div className="fixed inset-0 z-30" style={{ background: 'rgba(10,14,20,.35)' }} onClick={() => setHover(false)} />}
      <div className="relative flex-none transition-[width] duration-150" style={{ width: narrow ? 0 : pinned ? WIDE : RAIL }} onMouseLeave={narrow ? undefined : onLeave}>
      <aside
        className={`absolute inset-y-0 left-0 z-40 flex flex-col overflow-hidden border-r py-[18px] transition-[width,box-shadow] duration-150 ${wide ? 'px-3' : 'px-2'}`}
        style={{ width: wide ? WIDE : RAIL, display: narrow && !wide ? 'none' : undefined, background: 'var(--surface)', borderColor: 'var(--border)', boxShadow: !pinned && hover ? '0 12px 32px rgba(23,33,43,0.16)' : 'none' }}
      >
        <div className={`flex items-center gap-[9px] pb-[18px] pt-0.5 ${wide ? 'px-2' : 'justify-center'}`}>
          {wide ? <BrandMark color={site.color} mark={site.mark} /> : (
            // 접힌 상태: 로고에 마우스를 올리거나 누르면 메뉴가 펼쳐짐 (아이콘 위에서는 펼치지 않음)
            <button type="button" onMouseEnter={onEnter} onClick={expand} title="메뉴 펼치기" className="flex flex-col items-center gap-1 rounded-md">
              <BrandMark color={site.color} mark={site.mark} />
              <span className="text-slate-400"><Chevron open={false} /></span>
            </button>
          )}
          {wide && (
            <>
              <div className="min-w-0 flex-1 whitespace-nowrap leading-tight">
                <div className="text-[15px] font-bold">{site.name}</div>
                <div className="text-[11px]" style={{ color: 'var(--text-faint)' }}>{site.sub}</div>
              </div>
              <button
                type="button"
                onClick={togglePin}
                title={narrow ? '메뉴 닫기' : pinned ? '메뉴 접기 (로고에 마우스를 올리면 펼쳐짐)' : '메뉴 고정'}
                className={`flex-none rounded-md p-1 transition hover:bg-[#E3E8EE] ${pinned ? 'text-accent-700' : 'text-slate-400 hover:text-slate-800'}`}
              >
                <PinIcon pinned={pinned} />
              </button>
            </>
          )}
        </div>

        {!wide && (
          <nav className="flex-1 overflow-y-auto overflow-x-hidden">
            {MENU.map((g, gi) => {
              const items = g.items.filter((m) => !m.perm || can(m.perm))
              if (!items.length) return null
              return (
                <div key={g.group} className={gi ? 'mt-1.5 border-t pt-1.5' : ''} style={{ borderColor: 'var(--border)' }}>
                  {items.map((m) => (
                    <NavLink
                      key={m.to}
                      to={m.to}
                      end={m.end}
                      aria-label={`${g.group} · ${m.label}`}
                      onMouseEnter={(e) => { const r = e.currentTarget.getBoundingClientRect(); setTip({ label: m.label, group: g.group, top: r.top + r.height / 2 }) }}
                      onMouseLeave={() => setTip(null)}
                      className={({ isActive }) =>
                        `mb-px flex h-9 items-center justify-center rounded-md transition ${
                          isActive ? 'bg-accent-100 text-accent-700' : 'text-slate-500 hover:bg-[#E3E8EE] hover:text-slate-800'
                        }`
                      }
                    >
                      <Icon name={m.icon} className="h-[18px] w-[18px]" />
                    </NavLink>
                  ))}
                </div>
              )
            })}
          </nav>
        )}

        {wide && <nav className="flex-1 overflow-y-auto overflow-x-hidden whitespace-nowrap">
          {MENU.map((g, gi) => {
            const items = g.items.filter((m) => !m.perm || can(m.perm))
            if (!items.length) return null
            const first = gi === 0 // 개요(대시보드)는 늘 보임
            const isOpen = first || open.includes(g.group)
            const here = current?.group === g.group
            return (
              <div key={g.group} className={first ? 'mb-2' : 'mb-1'}>
                {!first && (
                  <button type="button" onClick={() => toggle(g.group)} aria-expanded={isOpen}
                    className={`flex w-full items-center gap-1.5 rounded-md px-2.5 py-2 text-left text-[13px] font-bold transition hover:bg-[#E3E8EE] ${here && !isOpen ? 'text-accent-700' : 'text-slate-700'}`}>
                    <Chevron open={isOpen} />
                    <span className="flex-1">{g.group}</span>
                    {!isOpen && <span className="text-[11px] font-medium" style={{ color: 'var(--text-faint)' }}>{items.length}</span>}
                  </button>
                )}
                {isOpen && items.map((m) => (
                  <NavLink
                    key={m.to}
                    to={m.to}
                    end={m.end}
                    className={({ isActive }) =>
                      `mb-px flex items-center gap-2.5 rounded-md py-2 text-[13.5px] transition ${first ? 'px-2.5' : 'pl-[22px] pr-2.5'} ${
                        isActive ? 'bg-accent-100 font-semibold text-accent-700' : 'font-medium text-slate-500 hover:bg-[#E3E8EE] hover:text-slate-800'
                      }`
                    }
                  >
                    <Icon name={m.icon} className="h-[17px] w-[17px] flex-none" />
                    {m.label}
                  </NavLink>
                ))}
              </div>
            )
          })}
        </nav>}

        {!wide && (
          <div className="mt-auto flex justify-center border-t pt-3" style={{ borderColor: 'var(--border)' }}>
            <div title={user.name} className="flex h-[30px] w-[30px] flex-none items-center justify-center rounded-full border text-[12.5px] font-bold" style={{ background: 'var(--surface-alt)', borderColor: 'var(--border)' }}>
              {user.name?.[0] ?? '?'}
            </div>
          </div>
        )}

        {wide && <div className="mt-auto flex items-center gap-[9px] whitespace-nowrap border-t px-2.5 pt-3" style={{ borderColor: 'var(--border)' }}>
          <div className="flex h-[30px] w-[30px] flex-none items-center justify-center rounded-full border text-[12.5px] font-bold" style={{ background: 'var(--surface-alt)', borderColor: 'var(--border)' }}>
            {user.name?.[0] ?? '?'}
          </div>
          <div className="min-w-0 text-[12.5px] leading-snug">
            <b className="block truncate text-[13px]">{user.name}</b>
            <span style={{ color: 'var(--text-faint)' }}>{ROLES[user.role] ?? user.role}</span>
          </div>
          <NavLink to={site.accountPath} title="비밀번호 변경" className="ml-auto rounded-md p-1 text-slate-400 hover:bg-[#E3E8EE] hover:text-slate-800">
            <Icon name="key" className="h-4 w-4" />
          </NavLink>
          <button
            title="로그아웃"
            className="rounded-md p-1 text-slate-400 hover:bg-[#E3E8EE] hover:text-slate-800"
            onClick={() => {
              logout()
              navigate('/login')
            }}
          >
            <Icon name="logout" className="h-4 w-4" />
          </button>
        </div>}
      </aside>
      {!wide && tip && (
        <div className="pointer-events-none fixed z-50 -translate-y-1/2 whitespace-nowrap rounded-md px-2.5 py-1.5 text-[12.5px] font-semibold text-white shadow-lg"
          style={{ left: RAIL + 6, top: tip.top, background: '#1F2A37' }}>
          <span className="mr-1.5 font-medium text-slate-300">{tip.group}</span>{tip.label}
        </div>
      )}
      </div>

      <div className="flex min-w-0 flex-1 flex-col">
        <UpdateNotice />
        <header className="flex h-14 flex-none items-center justify-between gap-2 border-b px-3 md:gap-4 md:px-[22px]" style={{ background: 'var(--surface)', borderColor: 'var(--border)' }}>
          <div className="flex min-w-0 items-center gap-2 md:gap-3">
          {narrow && <button type="button" onClick={expand} title="메뉴" className="rounded-md px-1.5 py-1 text-[20px] leading-none text-slate-600 hover:bg-[#E3E8EE]">☰</button>}
          <div className="min-w-0 leading-tight">
            <div className="text-[11.5px] font-semibold uppercase tracking-[.02em]" style={{ color: 'var(--text-faint)' }}>{current?.group ?? ''}</div>
            <h2 className="truncate text-base font-bold">{current?.label ?? ''}</h2>
          </div>
          </div>
          {site.headerSearch}
          <div className="flex flex-none items-center gap-2.5 text-[12.5px]" style={{ color: 'var(--text-muted)' }}>
            {site.headerExtra}
            <span className="hidden font-mono lg:inline">{today}</span>
            {!narrow && user.department && <span className="badge" style={{ background: 'var(--surface-alt)', color: 'var(--text-muted)' }}>{user.department}</span>}
          </div>
        </header>
        <main ref={mainRef} className={`${site.cardTables ? 'card-tables ' : ''}flex-1 overflow-y-auto px-3 pb-[60px] pt-3 md:px-7 md:pt-6`}>
          <div className="mx-auto max-w-[1600px]">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
