import { useEffect, useState } from 'react'

// 조회 조건 [초기화]: 조건을 처음 값으로 되돌리고 다시 조회
// 사용: const reload = useReload(load) → onClick={() => { setFilter(INIT); reload() }}
// (상태가 바뀐 다음 화면에서 load 가 새 조건으로 돎)
export function useReload(load) {
  const [n, setN] = useState(0)
  useEffect(() => {
    if (n) load()
  }, [n])
  return () => setN((x) => x + 1)
}

export default function ResetButton({ onClick, className = '' }) {
  return (
    <button type="button" className={`btn-secondary ${className}`} title="검색 조건을 처음 상태로 되돌리고 다시 조회" onClick={onClick}>
      초기화
    </button>
  )
}
