import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

// Salesforce 의 ▾ 단추: 누르면 할 일 목록이 열린다. 카드 안에서 잘리지 않게 화면 맨 위에 그린다.
// items: [이름, 할 일, { danger }] (거짓 값은 건너뛴다)
export default function RowMenu({ items, label = '더 보기', className = '' }) {
  const list = items.filter(Boolean)
  const btn = useRef(null)
  const box = useRef(null)
  const [pos, setPos] = useState(null)
  const close = (focus) => { setPos(null); if (focus) btn.current?.focus() }
  useLayoutEffect(() => { if (pos) box.current?.querySelector('button')?.focus({ preventScroll: true }) }, [pos])
  useEffect(() => {
    if (!pos) return undefined
    const out = (e) => { if (!box.current?.contains(e.target) && !btn.current?.contains(e.target)) close() }
    const key = (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); close(true) }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
      e.preventDefault()
      const all = [...(box.current?.querySelectorAll('button') ?? [])]
      const i = all.indexOf(document.activeElement) + (e.key === 'ArrowDown' ? 1 : -1)
      all[(i + all.length) % all.length]?.focus()
    }
    const gone = () => close()
    document.addEventListener('mousedown', out)
    document.addEventListener('keydown', key)
    window.addEventListener('scroll', gone, true)
    window.addEventListener('resize', gone)
    return () => {
      document.removeEventListener('mousedown', out)
      document.removeEventListener('keydown', key)
      window.removeEventListener('scroll', gone, true)
      window.removeEventListener('resize', gone)
    }
  }, [pos])
  if (!list.length) return null
  const toggle = () => {
    if (pos) return close()
    const r = btn.current.getBoundingClientRect()
    const h = list.length * 34 + 10
    setPos({ right: Math.max(8, window.innerWidth - r.right), top: r.bottom + h > window.innerHeight ? Math.max(8, r.top - h) : r.bottom + 2 })
  }
  return (
    <>
      <button ref={btn} type="button" aria-label={label} title={label} aria-haspopup="true" aria-expanded={!!pos} onClick={toggle}
        className={`flex h-6 w-6 flex-none items-center justify-center rounded border bg-white text-slate-500 hover:bg-slate-100 hover:text-slate-800 ${className}`} style={{ borderColor: 'var(--border-strong)' }}>
        <svg viewBox="0 0 10 6" className="h-1.5 w-2.5" aria-hidden="true"><path d="M0 0h10L5 6z" fill="currentColor" /></svg>
      </button>
      {pos && createPortal(
        <div ref={box} className="fixed z-40 min-w-[130px] rounded-md border bg-white py-1 text-[13px] shadow-lg" style={{ ...pos, borderColor: 'var(--border)' }}>
          {list.map(([name, run, opt]) => (
            <button key={name} type="button" className={`block w-full whitespace-nowrap px-3.5 py-1.5 text-left hover:bg-slate-100 focus:bg-slate-100 focus:outline-none ${opt?.danger ? 'text-red-600' : ''}`}
              onClick={() => { close(true); run() }}>{name}</button>
          ))}
        </div>, document.body)}
    </>
  )
}
