import { useEffect, useState } from 'react'
import { api } from '../api'
import Modal from '../components/Modal'

// 영업 메일 보내기: 보낸 메일은 '메일' 활동으로 자동 기록 (거래처·연락처·영업기회·문의·리드)
// link: 기록할 곳 {customer_id|contact_id|opportunity_id|case_id|lead_id}
// pick: 받는 사람 후보를 가져올 곳 {customer_id} | {lead_id}, to: 처음 받는 사람, subject: 처음 제목
const MAX = 10 * 1024 * 1024
const split = (s) => s.split(/[,;\s]+/).map((x) => x.trim()).filter(Boolean)
const toBase64 = (file) => new Promise((resolve, reject) => {
  const r = new FileReader()
  r.onload = () => resolve(String(r.result).split(',')[1])
  r.onerror = reject
  r.readAsDataURL(file)
})

export default function MailModal({ link, pick, to = [], subject = '', onClose, onSent }) {
  const [status, setStatus] = useState(null)
  const [cands, setCands] = useState([])
  const [f, setF] = useState({ to: to.filter(Boolean).join(', '), cc: '', subject, body: '' })
  const [files, setFiles] = useState([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    api('/sales/mail/status').then(setStatus).catch(() => setStatus({ ready: false }))
    if (pick && (pick.customer_id || pick.lead_id)) api('/sales/mail/recipients', { params: pick }).then(setCands).catch(() => {})
  }, [])
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const add = (email) => {
    const cur = split(f.to)
    if (!cur.some((x) => x.toLowerCase() === email.toLowerCase())) setF({ ...f, to: [...cur, email].join(', ') })
  }
  const size = files.reduce((s, x) => s + x.size, 0)
  const send = async (e) => {
    e.preventDefault()
    setError('')
    if (size > MAX) return setError('첨부 파일은 합쳐서 10MB 까지입니다.')
    setBusy(true)
    try {
      const attachments = await Promise.all(files.map(async (x) => ({ name: x.name, content_b64: await toBase64(x) })))
      const r = await api('/sales/mail', { method: 'POST', body: { ...link, to: split(f.to), cc: split(f.cc), subject: f.subject, body: f.body, attachments } })
      onSent?.(r)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal title="메일 보내기" onClose={busy ? () => {} : onClose} wide>
      <form onSubmit={send} className="space-y-3">
        {status && !status.ready && <p className="rounded bg-red-50 px-3 py-2 text-[13px] text-red-700">메일 발송 설정이 없습니다. 관리자에게 문의하세요.</p>}
        {status?.need_my_email && <p className="rounded bg-amber-50 px-3 py-2 text-[13px] text-amber-800">내 이메일이 등록되어 있지 않아 보낼 수 없습니다. 관리자에게 이메일 등록을 요청하세요.</p>}
        <div>
          <label className="label">받는 사람 * <span className="font-normal text-slate-400">(쉼표로 여러 명)</span></label>
          <input className="input" value={f.to} onChange={set('to')} autoFocus placeholder="name@company.com" />
          {cands.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1">
              {cands.map((c) => (
                <button key={c.email} type="button" onClick={() => add(c.email)} title={c.email}
                  className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[12px] text-slate-700 hover:bg-slate-200">
                  + {c.name}{c.title ? ` ${c.title}` : ''}{c.primary ? ' ★' : ''}
                </button>
              ))}
            </div>
          )}
        </div>
        <div><label className="label">참조</label><input className="input" value={f.cc} onChange={set('cc')} /></div>
        <div><label className="label">제목 *</label><input className="input" value={f.subject} onChange={set('subject')} /></div>
        <div><label className="label">내용 *</label><textarea className="input" rows={9} value={f.body} onChange={set('body')} /></div>
        <div>
          <label className="label">첨부 <span className="font-normal text-slate-400">(5개, 합계 10MB 까지)</span></label>
          <input type="file" multiple className="text-[13px]" onChange={(e) => setFiles([...files, ...e.target.files].slice(0, 5))} />
          {files.length > 0 && (
            <ul className="mt-1 space-y-0.5 text-[12.5px]">
              {files.map((x, i) => (
                <li key={i}>{x.name} <span className="text-slate-400">({Math.ceil(x.size / 1024).toLocaleString()}KB)</span>
                  <button type="button" className="ml-2 text-red-600 hover:underline" onClick={() => setFiles(files.filter((_, j) => j !== i))}>빼기</button></li>
              ))}
            </ul>
          )}
        </div>
        <p className="text-[12px] text-slate-500">
          {status?.send_as_user ? `내 메일(${status.my_email})로 보냅니다.` : `회사 메일로 보내고, 회신은 내 메일${status?.my_email ? `(${status.my_email})` : ''}로 받습니다.`}
          {' '}보낸 메일은 활동에 '메일'로 남습니다.
        </p>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose} disabled={busy}>취소</button>
          <button className="btn-primary" disabled={busy || !status?.ready || status?.need_my_email || !split(f.to).length || !f.subject.trim() || !f.body.trim()}>
            {busy ? '보내는 중…' : '보내기'}
          </button>
        </div>
      </form>
    </Modal>
  )
}
