import { useEffect, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import { Badge, Empty, ListHeader } from './common'

// 결제조건 틀 (docs/12): PI 를 발행할 때 골라 입금 회차를 만든다. 틀을 고쳐도 이미 만든 수주의 회차는 그대로
export function PaymentTerms() {
  const { can } = useAuth()
  const [rows, setRows] = useState(null)
  const [editing, setEditing] = useState(null)
  const load = () => api('/sales/payment-terms', { params: { include_inactive: true } }).then(setRows).catch(() => setRows([]))
  useEffect(() => { load() }, [])
  return (
    <>
      <ListHeader type="setting" title="결제조건">
        {can('deal.write') && <button className="btn-primary" onClick={() => setEditing({})}>새 결제조건</button>}
      </ListHeader>
      <div className="card p-0">
        <table className="table">
          <thead><tr><th>이름</th><th>회차</th><th>메모</th><th>상태</th><th /></tr></thead>
          <tbody>
            {(rows ?? []).map((t) => (
              <tr key={t.id} className={t.is_active ? '' : 'text-slate-400'}>
                <td className="font-semibold">{t.name}</td>
                <td>{t.lines.map((l) => `${l.label} ${l.pct}% (${l.basis_label}${l.days ? ` + ${l.days}일` : ''})`).join(' → ')}</td>
                <td>{t.note}</td>
                <td>{t.is_active ? <Badge cls="bg-green-100 text-green-800">사용</Badge> : <Badge cls="bg-slate-200 text-slate-500">사용중지</Badge>}</td>
                <td className="text-right">{can('deal.write') && <button className="btn-secondary !py-1 text-[12px]" onClick={() => setEditing(t)}>수정</button>}</td>
              </tr>
            ))}
            {rows && !rows.length && <tr><td colSpan={5}><Empty>결제조건이 없습니다. PI 를 발행하려면 하나 이상 있어야 합니다. 예: 선수금 30% (PI 발행일) → 잔금 70% (선적일 + 30일)</Empty></td></tr>}
          </tbody>
        </table>
      </div>
      {editing && <TermForm term={editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); load() }} />}
    </>
  )
}

const LINE = { label: '', pct: '', basis: 'shipped', days: '0' }
function TermForm({ term, onClose, onSaved }) {
  const [f, setF] = useState({ name: term.name ?? '', note: term.note ?? '', is_active: term.is_active ?? true })
  const [lines, setLines] = useState(term.lines?.map((l) => ({ label: l.label, pct: String(l.pct), basis: l.basis, days: String(l.days) }))
    ?? [{ label: '선수금', pct: '30', basis: 'pi', days: '0' }, { label: '잔금', pct: '70', basis: 'shipped', days: '30' }])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (i, patch) => setLines(lines.map((l, j) => (j === i ? { ...l, ...patch } : l)))
  const sum = Math.round(lines.reduce((t, l) => t + (Number(l.pct) || 0), 0) * 100) / 100
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api(term.id ? `/sales/payment-terms/${term.id}` : '/sales/payment-terms', { method: term.id ? 'PUT' : 'POST',
        body: { ...f, lines: lines.map((l) => ({ ...l, pct: Number(l.pct), days: Number(l.days) || 0 })) } })
      onSaved()
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={term.id ? '결제조건 수정' : '새 결제조건'} onClose={onClose} size="max-w-3xl">
      <form onSubmit={save} className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">이름 *</label><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="예: T/T 30/70 (선적 후 30일)" autoFocus /></div>
          <div><label className="label">메모</label><input className="input" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></div>
        </div>
        <table className="table table-keep">
          <thead><tr><th>회차 이름</th><th className="w-24 text-right">비율 %</th><th className="w-36">기준일</th><th className="w-28 text-right">+ 일수</th><th className="w-12" /></tr></thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={i}>
                <td><input className="input" aria-label="회차 이름" value={l.label} onChange={(e) => set(i, { label: e.target.value })} /></td>
                <td><input className="input text-right" aria-label="비율" type="number" step="any" min="0" max="100" value={l.pct} onChange={(e) => set(i, { pct: e.target.value })} /></td>
                <td><select className="input" aria-label="기준일" value={l.basis} onChange={(e) => set(i, { basis: e.target.value })}><option value="pi">PI 발행일</option><option value="shipped">선적일</option></select></td>
                <td><input className="input text-right" aria-label="일수" type="number" min="0" max="365" value={l.days} onChange={(e) => set(i, { days: e.target.value })} /></td>
                <td>{lines.length > 1 && <button type="button" className="text-xs text-red-600 hover:underline" onClick={() => setLines(lines.filter((_, j) => j !== i))}>삭제</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="flex items-center gap-3 text-[13px]">
          <button type="button" className="btn-secondary" disabled={lines.length >= 10} onClick={() => setLines([...lines, { ...LINE, pct: sum < 100 ? String(Math.round((100 - sum) * 100) / 100) : '' }])}>+ 회차</button>
          <span className={sum === 100 ? 'text-green-700' : 'font-semibold text-red-600'}>합계 {sum}%{sum !== 100 && ' — 100% 여야 합니다'}</span>
          {term.id && <label className="ml-auto flex items-center gap-1.5"><input type="checkbox" checked={f.is_active} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />사용</label>}
        </div>
        {term.id && <p className="text-[12px] text-slate-500">고친 내용은 앞으로 발행하는 PI 부터 적용됩니다. 이미 만든 입금 회차는 바뀌지 않습니다.</p>}
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>취소</button>
          <button className="btn-primary" disabled={busy || !f.name.trim() || sum !== 100 || lines.some((l) => !l.label.trim())}>저장</button>
        </div>
      </form>
    </Modal>
  )
}
