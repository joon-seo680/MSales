import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { draft } from '../api'

// 지금 열린 화면의 빌드 = index.html 이 불러온 JS 파일 경로 (개발 모드에서는 없음 → 확인 안 함)
const MY_BUILD = document.querySelector('script[type="module"][src*="/assets/"]')?.getAttribute('src') ?? null
const CHECK_MS = 2 * 60 * 1000

// 서버에 새 화면이 올라갔는지 확인: 2분마다 + 탭으로 돌아올 때
export function useOutdated() {
  const [outdated, setOutdated] = useState(false)
  useEffect(() => {
    if (!MY_BUILD) return undefined
    let stop = false
    const check = async () => {
      if (stop || document.hidden) return
      try {
        const res = await fetch('/api/version', { cache: 'no-store' })
        const { build } = await res.json()
        if (build && build !== MY_BUILD) setOutdated(true)
      } catch { /* 서버 재시작 중 등: 다음 확인 때 다시 */ }
    }
    const id = setInterval(check, CHECK_MS)
    const onVisible = () => { if (!document.hidden) check() }
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onVisible)
    check()
    return () => {
      stop = true
      clearInterval(id)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onVisible)
    }
  }, [])
  return outdated
}

// 업데이트 안내 띠 + 다른 화면으로 옮길 때 자동으로 새 화면 불러오기
export default function UpdateNotice() {
  const outdated = useOutdated()
  const { pathname } = useLocation()
  const shownAt = useRef(null)

  useEffect(() => {
    if (!outdated) return
    if (shownAt.current === null) { shownAt.current = pathname; return }
    // 메뉴를 옮기면 앞 화면의 입력은 이미 사라졌으므로 바로 새 화면을 불러와도 잃는 것이 없음
    if (pathname !== shownAt.current) window.location.reload()
  }, [outdated, pathname])

  if (!outdated) return null
  const reload = () => {
    if (draft.dirty && !window.confirm('저장하지 않은 입력이 있습니다. 새로고침하면 입력한 내용이 사라집니다.\n그래도 새로고침할까요?')) return
    window.location.reload()
  }
  return (
    <div className="flex flex-none items-center justify-center gap-3 border-b border-amber-300 bg-amber-50 px-4 py-2 text-[13px] text-amber-900">
      <span>🔔 프로그램이 업데이트되었습니다. 입력 중인 내용을 저장한 뒤 새로고침해 주세요.</span>
      <button type="button" onClick={reload}
        className="rounded-md bg-amber-500 px-3 py-1 text-[12.5px] font-semibold text-white hover:bg-amber-600">
        새로고침
      </button>
    </div>
  )
}
