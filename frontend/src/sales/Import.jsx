import { useState } from 'react'
import { api, downloadFile } from '../api'
import Pager, { usePaged } from '../components/Pager'
import { Badge, Empty, ListHeader } from './common'

// 엑셀 가져오기: 양식 내려받기 → 채워서 올리기 → 미리보기 → 확정 (오류 줄은 건너뜀)
const KINDS = [
  ['accounts', '거래처', '같은 이름의 거래처가 있으면 영업정보(구분·등급·업종·웹사이트·담당·설명)만 갱신합니다. 새 거래처는 M.MFG 고객에도 생깁니다.'],
  ['contacts', '연락처', '거래처명은 이미 등록된 거래처여야 합니다. 같은 거래처에 같은 이메일(없으면 같은 이름)이 있으면 갱신합니다.'],
  ['leads', '리드', '전환 안 된 리드 중 같은 이메일(없으면 같은 회사·이름)이 있으면 갱신합니다.'],
  ['opportunities', '영업기회', '항상 새로 만듭니다. 같은 거래처에 같은 이름의 영업기회가 있으면 오류로 건너뜁니다.'],
]
const ORDER = '거래처 → 연락처 → 영업기회 순서로 올리세요 (연락처·영업기회는 거래처가 먼저 있어야 함).'
const STATUS = {
  new: ['신규', 'bg-green-100 text-green-800'], update: ['갱신', 'bg-sky-100 text-sky-800'],
  same: ['변경없음', 'bg-slate-100 text-slate-500'], error: ['오류·제외', 'bg-red-100 text-red-700'],
}
const FIELD = { account_type: '구분', rating: '등급', industry: '업종', website: '웹사이트', description: '설명', owner_id: '담당', title: '직책',
  department: '부서', phone: '전화', mobile: '휴대폰', email: '이메일', note: '메모', name: '이름', is_primary: '주 담당자', company: '회사', source: '경로' }
const toBase64 = (file) => new Promise((resolve, reject) => {
  const r = new FileReader()
  r.onload = () => resolve(String(r.result).split(',')[1])
  r.onerror = reject
  r.readAsDataURL(file)
})

export function ImportPage() {
  const [kind, setKind] = useState('accounts')
  const [file, setFile] = useState(null)
  const [b64, setB64] = useState(null)
  const [res, setRes] = useState(null)
  const [filter, setFilter] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const rows = (res?.items ?? []).filter((r) => !filter || r.status === filter || (filter === 'warn' && r.warnings.length))
  const pg = usePaged(rows, 50, 'sales-import')
  const reset = (k) => { setKind(k); setFile(null); setB64(null); setRes(null); setError(''); setFilter(''); setDone(null) }
  const run = async (apply, f = file, content = b64) => {
    setBusy(true)
    setError('')
    try {
      const r = await api(`/sales/import/${kind}`, { method: 'POST', body: { filename: f.name, content_b64: content, apply } })
      if (apply) { setDone(r.summary); setRes(null); setFile(null); setB64(null) } else setRes(r)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const choose = async (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    setFile(f)
    setDone(null)
    const content = await toBase64(f)
    setB64(content)
    run(false, f, content)
  }
  const s = res?.summary
  const doable = s ? s.new + s.update : 0
  const desc = KINDS.find(([k]) => k === kind)
  return (
    <>
      <ListHeader type="import" title="엑셀 가져오기" />
      <div className="card p-0">
        <div className="flex flex-wrap gap-1 border-b px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
          {KINDS.map(([k, label]) => (
            <button key={k} type="button" onClick={() => reset(k)}
              className={`rounded-full px-3 py-1 text-[12.5px] ${kind === k ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{label}</button>
          ))}
        </div>
        <div className="space-y-3 px-4 py-3">
          <p className="text-[13px] text-slate-600">{desc[2]}<br /><span className="text-slate-400">{ORDER}</span></p>
          <div className="flex flex-wrap items-center gap-2">
            <button className="btn-secondary" onClick={() => downloadFile(`/sales/import/${kind}/template`).catch((e) => alert(e.message))}>① 양식 내려받기</button>
            <label className={`btn-primary cursor-pointer ${busy ? 'pointer-events-none opacity-60' : ''}`}>
              ② 채운 파일 올리기 (미리보기)
              <input type="file" accept=".xlsx" className="hidden" onChange={choose} />
            </label>
            {file && <span className="text-[13px] text-slate-500">{file.name}</span>}
            {busy && <span className="text-[13px] text-slate-500">확인 중…</span>}
          </div>
          {error && <p className="text-sm text-red-600">{error}</p>}
          {done && (
            <p className="rounded bg-green-50 px-3 py-2 text-[13px] text-green-800">
              반영했습니다: 신규 {done.new}건 · 갱신 {done.update}건{done.error ? ` · 오류로 건너뜀 ${done.error}건` : ''}
            </p>
          )}
        </div>
        {res && (
          <>
            <div className="flex flex-wrap items-center gap-1.5 border-t px-4 py-2.5" style={{ borderColor: 'var(--border)' }}>
              {[['', `전체 ${s.total}`], ['new', `신규 ${s.new}`], ['update', `갱신 ${s.update}`], ['same', `변경없음 ${s.same}`], ['error', `오류 ${s.error}`], ['warn', `주의 ${s.warnings}`]].map(([k, v]) => (
                <button key={k} type="button" onClick={() => setFilter(k)}
                  className={`rounded-full px-2.5 py-0.5 text-[12px] ${filter === k ? 'bg-slate-700 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'}`}>{v}</button>
              ))}
              <button className="btn-primary ml-auto" disabled={busy || !doable} onClick={() => run(true)}>③ {doable}건 반영</button>
            </div>
            <div className="overflow-x-auto">
              <table className="table">
                <thead><tr><th className="w-14">줄</th><th>내용</th><th className="w-24">결과</th><th>안내</th></tr></thead>
                <tbody>
                  {pg.rows.map((r) => (
                    <tr key={r.row}>
                      <td className="text-right text-slate-500">{r.row}</td>
                      <td className="font-medium">{r.label}</td>
                      <td><Badge cls={STATUS[r.status][1]}>{STATUS[r.status][0]}</Badge></td>
                      <td className="text-[12.5px]">
                        {r.errors.map((e, i) => <div key={i} className="text-red-600">{e}</div>)}
                        {r.warnings.map((e, i) => <div key={i} className="text-amber-700">{e}</div>)}
                        {r.changes.length > 0 && <div className="text-slate-500">바뀌는 칸: {r.changes.map((c) => FIELD[c] ?? c).join(', ')}</div>}
                      </td>
                    </tr>
                  ))}
                  {!rows.length && <tr><td colSpan={4}><Empty>해당하는 줄이 없습니다.</Empty></td></tr>}
                </tbody>
              </table>
            </div>
            <div className="px-4 pb-2"><Pager pg={pg} /></div>
          </>
        )}
      </div>
    </>
  )
}
