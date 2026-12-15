import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'

// 열린 모달 순서. 모달 위에 모달(예: 품목 검색 팝업)이 뜨면 Esc 는 맨 위 것만 닫는다.
const stack = []

export default function Modal({ title, onClose, children, wide, size }) {
  const id = useRef(Symbol('modal'))
  const close = useRef(onClose)
  close.current = onClose

  useEffect(() => {
    const me = id.current
    stack.push(me)
    const onKey = (e) => {
      if (e.key === 'Escape' && stack[stack.length - 1] === me) {
        e.stopPropagation()
        close.current()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      stack.splice(stack.indexOf(me), 1)
    }
  }, [])

  const width = size ?? (wide ? 'max-w-5xl' : 'max-w-[640px]')
  return createPortal(
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto px-2 py-[3vh] sm:px-5 sm:py-[5vh]" style={{ background: 'rgba(10,14,20,.45)' }}>
      <div className={`modal-in mb-[5vh] w-full ${width} rounded-[14px] shadow-lg`} style={{ background: 'var(--surface)' }}>
        <div className="flex items-center justify-between border-b px-5 py-4" style={{ borderColor: 'var(--border)' }}>
          <h3 className="text-[15px] font-bold">{title}</h3>
          <button type="button" className="rounded-md px-1.5 py-0.5 text-lg leading-none text-slate-400 hover:bg-[#E3E8EE] hover:text-slate-800" onClick={onClose}>
            ✕
          </button>
        </div>
        <div className="p-3.5 sm:p-5">{children}</div>
      </div>
    </div>,
    document.body,
  )
}
