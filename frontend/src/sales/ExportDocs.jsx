import { useEffect, useState } from 'react'
import { api, fmtDateTime, fmtQty, openFile } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import { Empty, Section } from './common'

const LANG = { en: '영문', ko: '국문' }
const PK = ['net_weight', 'gross_weight', 'dimensions', 'boxes']
const str = (v) => (v == null ? '' : String(v))

// 견적 화면의 '수출 서류': 견적 자료로 5종 서류를 만들고(PDF), 고객에게 보냈으면 발행 기록을 남긴다
export default function ExportDocs({ quote }) {
  const { can } = useAuth()
  const [d, setD] = useState(null)
  const [editing, setEditing] = useState(false)
  const [issuing, setIssuing] = useState(null) // {doc_type, label, lang}
  const [error, setError] = useState('')
  useEffect(() => { api(`/sales/quotes/${quote.id}/documents`).then(setD).catch((e) => setError(e.message)) }, [quote.id])
  if (!d) return error ? <p className="text-sm text-red-600">{error}</p> : null
  const w = can('sales.write')
  const noPack = d.packing.some((p) => p.net_weight == null || p.gross_weight == null || p.boxes == null)
  const view = (t, lang) => openFile(`/sales/quotes/${quote.id}/documents/${t.key}?lang=${lang}`).catch((e) => setError(e.message))
  return (
    <Section title="수출 서류" action={w && <button className="btn-secondary px-2.5 py-1 text-[12.5px]" onClick={() => setEditing(true)}>서류 조건·포장 정보</button>}>
      {error && <p className="px-4 pt-2 text-sm text-red-600">{error}</p>}
      <div className="overflow-x-auto">
        <table className="table">
          <thead><tr><th>서류</th><th>보기 (PDF)</th>{w && <th>보낸 기록 남기기</th>}</tr></thead>
          <tbody>
            {d.doc_types.map((t) => (
              <tr key={t.key}>
                <td className="font-semibold">{t.label}{t.key === 'pl' && noPack && <div className="text-[11.5px] font-normal text-amber-700">무게·박스 수가 빈 품목이 있어 합계가 찍히지 않습니다</div>}</td>
                <td className="whitespace-nowrap">{t.langs.map((l) => <button key={l} type="button" className="btn-secondary mr-1 !px-2.5 !py-1 text-[12px]" onClick={() => view(t, l)}>{LANG[l]}</button>)}</td>
                {w && <td className="whitespace-nowrap">{t.langs.map((l) => <button key={l} type="button" className="mr-3 text-[12.5px] text-blue-700 hover:underline" onClick={() => setIssuing({ doc_type: t.key, label: t.label, lang: l })}>{LANG[l]} 보냄</button>)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="px-4 py-3">
        <h4 className="mb-1 text-[12.5px] font-bold" style={{ color: 'var(--text-muted)' }}>발행 기록 ({d.issues.length})</h4>
        {d.issues.length ? (
          <ul className="space-y-1 text-[12.5px]">
            {d.issues.map((i) => <li key={i.id}><b>{i.label}</b> {LANG[i.lang]}{i.recipient && ` → ${i.recipient}`}{i.note && ` · ${i.note}`} <span className="text-slate-500">{fmtDateTime(i.created_at)} · {i.by}</span></li>)}
          </ul>
        ) : <p className="text-[12.5px]" style={{ color: 'var(--text-faint)' }}>아직 없습니다. 서류를 보낸 뒤 [보냄]을 누르면 누가 언제 누구에게 보냈는지 남습니다.</p>}
      </div>
      {editing && <InfoModal quote={quote} d={d} onClose={() => setEditing(false)} onSaved={(r) => { setEditing(false); setD(r) }} />}
      {issuing && <IssueModal quote={quote} doc={issuing} onClose={() => setIssuing(null)} onSaved={(r) => { setIssuing(null); setD(r) }} />}
    </Section>
  )
}

function InfoModal({ quote, d, onClose, onSaved }) {
  const [f, setF] = useState({ price_terms: str(d.price_terms), warranty_terms: str(d.warranty_terms), packing_terms: str(d.packing_terms) })
  const [rows, setRows] = useState(d.packing.map((p) => ({ ...p, ...Object.fromEntries(PK.map((k) => [k, str(p[k])])) })))
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const set = (i, k) => (e) => setRows(rows.map((r, j) => (j === i ? { ...r, [k]: e.target.value } : r)))
  const num = (v) => (v === '' ? null : Number(v))
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      onSaved(await api(`/sales/quotes/${quote.id}/documents`, { method: 'PUT', body: { ...f,
        packing: rows.map((r) => ({ quote_line_id: r.quote_line_id, net_weight: num(r.net_weight), gross_weight: num(r.gross_weight), dimensions: r.dimensions || null, boxes: num(r.boxes) })) } }))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={`서류 조건·포장 정보 · ${quote.quote_no}`} onClose={onClose} wide>
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          <div><label className="label">가격 조건 (인코텀즈)</label><input className="input" value={f.price_terms} onChange={(e) => setF({ ...f, price_terms: e.target.value })} placeholder="예: FOB Busan" /></div>
          <div><label className="label">보증 조건</label><input className="input" value={f.warranty_terms} onChange={(e) => setF({ ...f, warranty_terms: e.target.value })} placeholder="예: 12 months from shipment" /></div>
          <div><label className="label">포장 조건</label><input className="input" value={f.packing_terms} onChange={(e) => setF({ ...f, packing_terms: e.target.value })} placeholder="예: Export standard packing" /></div>
        </div>
        <div className="overflow-x-auto">
          <table className="table table-keep">
            <thead><tr><th>제품</th><th className="text-right">수량</th><th className="w-28 text-right">순중량 kg</th><th className="w-28 text-right">총중량 kg</th><th className="w-44">치수 (cm)</th><th className="w-24 text-right">박스 수</th></tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={r.quote_line_id}>
                  <td className="min-w-[160px]">{r.material}{r.spec ? ` / ${r.spec}` : ''}</td><td className="whitespace-nowrap text-right">{fmtQty(r.quantity)} {r.unit}</td>
                  <td><input className="input text-right" aria-label="순중량" type="number" step="any" min="0" value={r.net_weight} onChange={set(i, 'net_weight')} /></td>
                  <td><input className="input text-right" aria-label="총중량" type="number" step="any" min="0" value={r.gross_weight} onChange={set(i, 'gross_weight')} /></td>
                  <td><input className="input" aria-label="치수" value={r.dimensions} onChange={set(i, 'dimensions')} placeholder="120 x 80 x 100" /></td>
                  <td><input className="input text-right" aria-label="박스 수" type="number" min="0" step="1" value={r.boxes} onChange={set(i, 'boxes')} /></td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={6}><Empty>품목이 없습니다.</Empty></td></tr>}
            </tbody>
          </table>
        </div>
        <p className="text-[12px] text-slate-500">중량은 그 줄 전체 수량의 합입니다(개당 아님). 납기·결제 조건은 견적의 값을 씁니다.</p>
        {error && <p className="whitespace-pre-line text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy}>저장</button></div>
      </form>
    </Modal>
  )
}

function IssueModal({ quote, doc, onClose, onSaved }) {
  const [f, setF] = useState({ recipient: quote.contact_email || quote.contact_name || '', note: '' })
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const save = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      onSaved(await api(`/sales/quotes/${quote.id}/documents/issue`, { method: 'POST', body: { doc_type: doc.doc_type, lang: doc.lang, ...f } }))
    } catch (err) {
      setError(err.message)
      setBusy(false)
    }
  }
  return (
    <Modal title={`보낸 기록 · ${doc.label} (${LANG[doc.lang]})`} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <div><label className="label">받는 사람</label><input className="input" value={f.recipient} onChange={(e) => setF({ ...f, recipient: e.target.value })} autoFocus /></div>
        <div><label className="label">메모</label><input className="input" value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} placeholder="예: 메일로 발송" /></div>
        <p className="text-[12px] text-slate-500">기록만 남기며 메일을 보내지는 않습니다.</p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2"><button type="button" className="btn-secondary" onClick={onClose}>취소</button><button className="btn-primary" disabled={busy}>기록</button></div>
      </form>
    </Modal>
  )
}
