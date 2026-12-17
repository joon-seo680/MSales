import { useEffect, useRef, useState } from 'react'
import { api, confirmDelete, downloadFile, openFile } from '../api'
import { useAuth } from '../auth'
import { Empty, Section, fmtDate } from './common'

export const size = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(n / 1024))}KB`)
const MAX = 20 * 1024 * 1024
const toBase64 = (file) => new Promise((resolve, reject) => {
  const r = new FileReader()
  r.onload = () => resolve(String(r.result).split(',')[1] ?? '')
  r.onerror = () => reject(new Error('파일을 읽을 수 없습니다.'))
  r.readAsDataURL(file)
})

// 자료 하나의 첨부파일: 목록·올리기·열기
export function useFiles(type, id) {
  const [rows, setRows] = useState([])
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const load = () => api(`/sales/files/${type}/${id}`).then(setRows).catch((e) => setError(e.message))
  useEffect(() => { load() }, [type, id])
  const upload = async (files) => {
    setError('')
    const failed = []
    for (const f of files) {
      setBusy(f.name)
      try {
        if (f.size > MAX) throw new Error('20MB 까지 올릴 수 있습니다')
        await api(`/sales/files/${type}/${id}`, { method: 'POST', body: { name: f.name, content_b64: await toBase64(f) } })
      } catch (e) {
        failed.push(`${f.name}: ${e.message}`)
      }
    }
    setBusy('')
    if (failed.length) setError(failed.join('\n'))
    load()
  }
  const save = (f) => downloadFile(`/sales/file/${f.id}`).catch((e) => setError(e.message))
  const open = (f) => (f.viewable ? openFile(`/sales/file/${f.id}?inline=true`).catch((e) => setError(e.message)) : save(f))
  const remove = async (f) => { if (await confirmDelete(`파일 '${f.file_name}'`, `/sales/file/${f.id}`)) load() }
  return { rows, busy, error, upload, open, save, remove }
}

// 상세 화면의 '파일' 묶음: 누르면 열기(PDF·그림) 또는 내려받기, 끌어다 놓아 올리기
export function FileSection({ type, id }) {
  const { can } = useAuth()
  const { rows, busy, error, upload, open, save, remove } = useFiles(type, id)
  const [over, setOver] = useState(false)
  const input = useRef(null)
  const w = can('sales.write')
  return (
    <Section type="file" title="파일" count={rows.length}
      action={w && <button type="button" className="btn-secondary px-2 py-1 text-xs" disabled={!!busy} onClick={() => input.current.click()}>{busy ? '올리는 중…' : '올리기'}</button>}>
      <div onDragOver={(e) => { if (w) { e.preventDefault(); setOver(true) } }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { if (!w) return; e.preventDefault(); setOver(false); upload([...e.dataTransfer.files]) }} style={over ? { background: 'var(--info-soft)' } : undefined}>
        <input ref={input} type="file" multiple className="hidden" onChange={(e) => { const fs = [...e.target.files]; e.target.value = ''; upload(fs) }} />
        {error && <p className="whitespace-pre-line px-4 pt-2 text-[12.5px] text-red-600">{error}</p>}
        {rows.length ? (
          <ul>
            {rows.map((f) => (
              <li key={f.id} className="flex items-start gap-2 border-b px-4 py-2 text-[13px] last:border-0" style={{ borderColor: 'var(--border)' }}>
                <div className="min-w-0 flex-1">
                  <button type="button" className="break-all text-left text-blue-700 hover:underline" onClick={() => open(f)}>{f.file_name}</button>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>{size(f.size)} · {fmtDate(f.created_at)}{f.by ? ` · ${f.by}` : ''}</div>
                </div>
                {f.viewable && <button type="button" className="text-[12px] text-slate-500 hover:underline" onClick={() => save(f)}>받기</button>}
                {w && <button type="button" className="text-[12px] text-red-600 hover:underline" onClick={() => remove(f)}>삭제</button>}
              </li>
            ))}
          </ul>
        ) : <Empty>{w ? '파일이 없습니다. 여기에 끌어다 놓아도 올라갑니다.' : '파일이 없습니다.'}</Empty>}
      </div>
    </Section>
  )
}
