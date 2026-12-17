import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Empty, ListHeader, Section } from './common'

// 전역 검색 결과 (머리줄 검색 칸에서 온다)
export function SearchPage() {
  const [sp, setSp] = useSearchParams()
  const q = sp.get('q') ?? ''
  const [v, setV] = useState(q)
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    setV(q)
    setR(null)
    setError('')
    if (q.trim().length < 2) return undefined
    let live = true
    api('/sales/search', { params: { q, per: 6 } }).then((x) => live && setR(x)).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [q])
  return (
    <>
      <ListHeader type="search" title={r ? `'${q}' ${r.total.toLocaleString()}건` : '전역 검색'}>
        <form className="flex min-w-0 flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); setSp({ q: v.trim() }) }}>
          <input className="input w-[305px]" value={v} onChange={(e) => setV(e.target.value)} placeholder="두 글자 이상" autoFocus={!q} aria-label="검색어" /><button className="btn-primary" disabled={v.trim().length < 2}>찾기</button>
        </form>
      </ListHeader>
      {error && <p className="text-sm text-red-600">{error}</p>}
      {q.trim().length < 2 && <div className="card"><Empty>이름·번호·이메일·전화의 일부를 두 글자 이상 넣으세요.</Empty></div>}
      {q.trim().length >= 2 && !r && !error && <p className="text-slate-500">찾는 중…</p>}
      {r && !r.groups.length && <div className="card"><Empty>찾는 자료가 없습니다.</Empty></div>}
      <div className="grid items-start gap-3 lg:grid-cols-2">
        {r?.groups.map((g) => (
          <Section key={g.key} type={g.key} title={g.label} count={g.total}
            action={g.total > g.rows.length && <Link className="text-[12.5px] text-blue-700 hover:underline" to={`${g.list}?q=${encodeURIComponent(q)}`}>모두 보기 →</Link>}>
            <ul>{g.rows.map((x, i) => (
              <li key={i} className="border-b last:border-0" style={{ borderColor: 'var(--border)' }}><Link to={x.link} className="block px-4 py-2 hover:bg-[#f3f5f8]">
                <span className="block break-words text-[13.5px] font-semibold text-blue-700">{x.title}</span>{x.sub && <span className="text-[12px]" style={{ color: 'var(--text-muted)' }}>{x.sub}</span>}</Link></li>
            ))}</ul>
          </Section>
        ))}
      </div>
    </>
  )
}
