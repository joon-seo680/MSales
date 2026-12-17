import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, confirmDelete, fmtDateTime } from '../api'
import { useAuth } from '../auth'
import Modal from '../components/Modal'
import { Badge, Empty, ListHeader, OBJ, Pills, Section } from './common'

let peopleCache = null
function usePeople() {
  const [p, setP] = useState(peopleCache ?? [])
  useEffect(() => { if (!peopleCache) api('/sales/people').then((r) => { peopleCache = r; setP(r) }).catch(() => {}) }, [])
  return p
}

// 글 입력 칸: '@' 를 치면 이름 후보가 나온다
function MentionInput({ value, onChange, people, placeholder, rows = 2, onSubmit }) {
  const ref = useRef(null)
  const [at, setAt] = useState(null) // {start, word}
  const [pick, setPick] = useState(0)
  const found = at ? people.filter((p) => p.name.includes(at.word)).slice(0, 6) : []
  const scan = (el) => {
    const m = el.value.slice(0, el.selectionStart).match(/@([^\s@]{0,20})$/)
    setAt(m ? { start: el.selectionStart - m[0].length, word: m[1] } : null)
    setPick(0)
  }
  const choose = (p) => {
    const end = at.start + 1 + at.word.length
    const next = `${value.slice(0, at.start)}@${p.name} ${value.slice(end)}`
    const pos = at.start + p.name.length + 2
    onChange(next)
    setAt(null)
    requestAnimationFrame(() => { ref.current?.focus(); ref.current?.setSelectionRange(pos, pos) })
  }
  const key = (e) => {
    if (e.nativeEvent.isComposing) return
    if (found.length) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setPick((i) => (i + (e.key === 'ArrowDown' ? 1 : found.length - 1)) % found.length); return }
      if (e.key === 'Enter' || e.key === 'Tab') { e.preventDefault(); choose(found[pick]); return }
      if (e.key === 'Escape') { e.stopPropagation(); setAt(null); return }
    }
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); onSubmit?.() }
  }
  return (
    <div className="relative">
      <textarea ref={ref} className="input" rows={rows} placeholder={placeholder} value={value} onKeyDown={key}
        onChange={(e) => { onChange(e.target.value); scan(e.target) }} onClick={(e) => scan(e.target)} onBlur={() => setTimeout(() => setAt(null), 150)} />
      {found.length > 0 && (
        <ul className="absolute left-2 top-full z-30 -mt-1 w-48 overflow-hidden rounded-md border shadow-lg" style={{ background: 'var(--surface)', borderColor: 'var(--border)' }}>
          {found.map((p, i) => <li key={p.id}><button type="button" className={`block w-full px-3 py-1.5 text-left text-[13px] ${i === pick ? 'bg-[#E3E8EE] font-semibold' : ''}`} onMouseDown={(e) => { e.preventDefault(); choose(p) }}>@{p.name}</button></li>)}
        </ul>
      )}
    </div>
  )
}

// 본문의 @이름 강조 (긴 이름부터)
function Body({ text, people }) {
  const names = people.map((p) => p.name).filter(Boolean).sort((a, b) => b.length - a.length).map((n) => n.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const parts = names.length ? text.split(new RegExp(`(@(?:${names.join('|')}))`, 'g')) : [text]
  return <div className="whitespace-pre-wrap break-words text-[13.5px]">{parts.map((s, i) => (i % 2 ? <b key={i} style={{ color: 'var(--info)' }}>{s}</b> : s))}</div>
}

function Composer({ people, onPost, placeholder = '글을 남기세요. @이름 을 쓰면 그 사람에게 알림이 갑니다.', button = '올리기' }) {
  const [v, setV] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const send = async () => {
    if (!v.trim() || busy) return
    setBusy(true)
    setError('')
    try {
      await onPost(v)
      setV('')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div>
      <MentionInput value={v} onChange={setV} people={people} placeholder={placeholder} onSubmit={send} />
      {error && <p className="mt-1 text-[12.5px] text-red-600">{error}</p>}
      <div className="mt-1.5 flex items-center justify-end gap-2"><span className="text-[11.5px]" style={{ color: 'var(--text-faint)' }}>Ctrl+Enter</span>
        <button type="button" className="btn-primary !py-1" disabled={busy || !v.trim()} onClick={send}>{button}</button></div>
    </div>
  )
}

function Post({ p, people, showTarget, onChange, onRemove }) {
  const { can } = useAuth()
  const w = can('sales.write')
  const [replying, setReplying] = useState(false)
  const act = async (path, method = 'POST') => {
    try {
      onChange(await api(`/sales/posts/${p.id}/${path}`, { method }))
    } catch (e) {
      alert(e.message)
    }
  }
  return (
    <article className="border-b px-4 py-3 last:border-0" style={{ borderColor: 'var(--border)' }}>
      <div className="mb-1 flex flex-wrap items-baseline gap-x-2 text-[12px]" style={{ color: 'var(--text-faint)' }}>
        <b className="text-[13px]" style={{ color: 'var(--text)' }}>{p.by}</b>
        {showTarget && p.target_link && <span>{OBJ[p.target_type]?.label ?? '그룹'} <Link className="text-blue-700 hover:underline" to={p.target_link}>{p.target_name ?? '(지워진 자료)'}</Link></span>}
        <span>{fmtDateTime(p.created_at)}</span>
        {w && p.can_delete && <button type="button" className="ml-auto text-red-600 hover:underline" onClick={async () => { if (await confirmDelete('이 글', `/sales/posts/${p.id}`, '댓글도 함께 지워집니다.')) onRemove(p.id) }}>삭제</button>}
      </div>
      <Body text={p.body} people={people} />
      <div className="mt-1.5 flex gap-3 text-[12px]">
        <button type="button" aria-pressed={p.liked} disabled={!w} className={p.liked ? 'font-semibold text-blue-700' : 'text-slate-500 hover:text-slate-800'} onClick={() => act('like')}>좋아요{p.likes ? ` ${p.likes}` : ''}</button>
        {w && <button type="button" className="text-slate-500 hover:text-slate-800" onClick={() => setReplying(!replying)}>댓글{p.comments.length ? ` ${p.comments.length}` : ''}</button>}
      </div>
      {p.comments.length > 0 && (
        <div className="mt-2 space-y-2 border-l-2 pl-3" style={{ borderColor: 'var(--border)' }}>
          {p.comments.map((c) => (
            <div key={c.id}>
              <div className="flex gap-2 text-[11.5px]" style={{ color: 'var(--text-faint)' }}><b style={{ color: 'var(--text)' }}>{c.by}</b>{fmtDateTime(c.created_at)}
                {w && c.can_delete && <button type="button" className="text-red-600 hover:underline" onClick={() => window.confirm('댓글을 지울까요?') && act(`comments/${c.id}`, 'DELETE')}>삭제</button>}</div>
              <Body text={c.body} people={people} />
            </div>
          ))}
        </div>
      )}
      {replying && <div className="mt-2"><Composer people={people} placeholder="댓글" button="댓글 달기" onPost={async (body) => { onChange(await api(`/sales/posts/${p.id}/comments`, { method: 'POST', body: { body } })); setReplying(false) }} /></div>}
    </article>
  )
}

// 글 목록 (20개씩 더 보기)
function Feed({ params, canPost, target, showTarget, empty }) {
  const people = usePeople()
  const [r, setR] = useState(null)
  const [error, setError] = useState('')
  const key = JSON.stringify(params)
  useEffect(() => {
    let live = true
    setR(null)
    api('/sales/posts', { params }).then((x) => { if (live) { setR(x); setError('') } }).catch((e) => live && setError(e.message))
    return () => { live = false }
  }, [key])
  const more = () => api('/sales/posts', { params: { ...params, before: r.rows[r.rows.length - 1].id } }).then((x) => setR({ rows: [...r.rows, ...x.rows], more: x.more })).catch((e) => setError(e.message))
  return (
    <>
      {canPost && <div className="border-b px-4 py-3" style={{ borderColor: 'var(--border)', background: 'var(--surface-alt)' }}>
        <Composer people={people} onPost={async (body) => { const p = await api('/sales/posts', { method: 'POST', body: { body, ...target } }); setR((x) => ({ more: false, ...x, rows: [p, ...(x?.rows ?? [])] })) }} /></div>}
      {error && <p className="px-4 py-2 text-sm text-red-600">{error}</p>}
      {(r?.rows ?? []).map((p) => <Post key={p.id} p={p} people={people} showTarget={showTarget} onChange={(n) => setR((x) => ({ ...x, rows: x.rows.map((y) => (y.id === n.id ? n : y)) }))}
        onRemove={(i) => setR((x) => ({ ...x, rows: x.rows.filter((y) => y.id !== i) }))} />)}
      {r && !r.rows.length && <Empty>{empty ?? '아직 글이 없습니다.'}</Empty>}
      {r?.more && <div className="p-3 text-center"><button type="button" className="btn-secondary" onClick={more}>더 보기</button></div>}
    </>
  )
}

// 상세 화면의 '글' 묶음
export function PostPanel({ type, id, bare }) {
  const { can } = useAuth()
  const feed = <Feed params={{ target_type: type, target_id: id }} target={{ target_type: type, target_id: id }} canPost={can('sales.write')} />
  return bare ? feed : <Section type="post" title="Chatter">{feed}</Section>
}

export function ChatterPage() {
  const { can } = useAuth()
  const [sp, setSp] = useSearchParams()
  const [groups, setGroups] = useState([])
  const [g, setG] = useState(null)
  const [modal, setModal] = useState(null) // 'new' | 'edit' | 'members'
  const [error, setError] = useState('')
  const gid = sp.get('group')
  const post = sp.get('post')
  const mine = sp.get('view') === 'mine'
  const following = sp.get('view') === 'following'
  const w = can('sales.write')
  const loadGroups = () => api('/sales/groups').then(setGroups).catch((e) => setError(e.message))
  const loadG = () => (gid ? api(`/sales/groups/${gid}`).then((x) => { setG(x); setError('') }).catch((e) => { setG(null); setError(e.message) }) : setG(null))
  useEffect(() => { loadGroups() }, [])
  useEffect(() => { setError(''); loadG() }, [gid])
  const join = async (path) => {
    try {
      await api(`/sales/groups/${gid}/${path}`, { method: 'POST' })
      await loadGroups()
      if (path === 'leave' && g.is_private) setSp({})
      else await loadG()
    } catch (e) {
      alert(e.message)
    }
  }
  const row = (active, label, onClick, right) => (
    <button key={label} type="button" onClick={onClick} className={`flex w-full items-center gap-2 px-4 py-2 text-left text-[13.5px] hover:bg-[#F1F4F7] ${active ? 'bg-accent-100 font-semibold text-accent-700' : ''}`}>
      <span className="min-w-0 flex-1 truncate">{label}</span>{right}</button>
  )
  return (
    <>
      <ListHeader type="post" title={gid ? g?.name ?? '그룹' : 'Chatter'}>{w && <button className="btn-primary" onClick={() => setModal('new')}>새 그룹</button>}</ListHeader>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}
      <div className="grid gap-3 lg:grid-cols-[260px_minmax(0,1fr)]">
        <div className="card self-start p-0 py-2">
          {row(!gid && !mine && !following && !post, '모든 글', () => setSp({}))}
          {row(mine, '나를 부른 글', () => setSp({ view: 'mine' }))}
          {row(following, '팔로우하는 계정', () => setSp({ view: 'following' }))}
          <div className="mt-2 border-t px-4 pb-1 pt-3 text-[12px] font-bold" style={{ borderColor: 'var(--border)', color: 'var(--text-muted)' }}>그룹 ({groups.length})</div>
          {groups.map((x) => row(String(x.id) === gid, x.name, () => setSp({ group: x.id }), <span className="flex-none text-[11.5px] font-normal text-slate-500">{x.is_private && '비공개 · '}{x.member_count}명{x.joined && ' ✓'}</span>))}
          {!groups.length && <p className="px-4 py-2 text-[12.5px] text-slate-500">그룹이 없습니다.</p>}
        </div>
        <div className="card self-start p-0">
          {g && (
            <div className="border-b px-4 py-3" style={{ borderColor: 'var(--border)' }}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="min-w-0 flex-1 text-[13px]">{g.is_private && <Badge cls="bg-violet-100 text-violet-800">비공개</Badge>} {g.description}</div>
                <button className="btn-secondary !py-1" onClick={() => setModal('members')}>멤버 {g.member_count}</button>
                {w && g.can_manage && <button className="btn-secondary !py-1" onClick={() => setModal('edit')}>그룹 수정</button>}
                {w && (g.joined ? <button className="btn-secondary !py-1" onClick={() => window.confirm('그룹에서 나갈까요?') && join('leave')}>나가기</button> : <button className="btn-primary !py-1" onClick={() => join('join')}>가입</button>)}
              </div>
            </div>
          )}
          {gid ? g && <Feed params={{ target_type: 'group', target_id: gid }} target={{ target_type: 'group', target_id: Number(gid) }} canPost={w && (g.joined || can('sales.manage'))} empty={g.joined ? '첫 글을 남겨 보세요.' : '아직 글이 없습니다. 가입하면 글을 쓸 수 있습니다.'} />
            : post ? <><div className="px-4 pt-3 text-[12.5px]"><button className="text-blue-700 hover:underline" onClick={() => setSp({})}>← 모든 글</button></div><Feed params={{ post }} showTarget empty="글이 지워졌거나 볼 수 없는 글입니다." /></>
              : <Feed params={mine ? { mine: true } : following ? { following: true } : {}} canPost={w && !mine && !following} showTarget
                empty={mine ? '나를 부른 글이 없습니다.' : following ? '팔로우하는 계정에 올라온 글이 없습니다. 계정 화면에서 [팔로우]를 누르면 그 계정의 글이 여기에 모입니다.' : undefined} />}
        </div>
      </div>
      {(modal === 'new' || modal === 'edit') && <GroupForm g={modal === 'edit' ? g : null} onClose={() => setModal(null)} onDeleted={() => { setModal(null); setSp({}); loadGroups() }}
        onSaved={(x) => { setModal(null); loadGroups(); setG(x); setSp({ group: x.id }) }} />}
      {modal === 'members' && g && <Members g={g} canManage={w && g.can_manage} onClose={() => setModal(null)} onChange={(x) => { setG(x); loadGroups() }} />}
    </>
  )
}

function GroupForm({ g, onClose, onSaved, onDeleted }) {
  const [f, setF] = useState({ name: g?.name ?? '', description: g?.description ?? '', is_private: g?.is_private ?? false })
  const [error, setError] = useState('')
  const save = async (e) => {
    e.preventDefault()
    try {
      onSaved(await api(g ? `/sales/groups/${g.id}` : '/sales/groups', { method: g ? 'PUT' : 'POST', body: f }))
    } catch (err) {
      setError(err.message)
    }
  }
  return (
    <Modal title={g ? '그룹 수정' : '새 그룹'} onClose={onClose}>
      <form onSubmit={save} className="space-y-3">
        <div><label className="label">이름 *</label><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus /></div>
        <div><label className="label">설명</label><textarea className="input" rows={2} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
        <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={f.is_private} onChange={(e) => setF({ ...f, is_private: e.target.checked })} />비공개 — 멤버(와 관리자)만 그룹과 글을 볼 수 있음</label>
        {error && <p className="text-sm text-red-600">{error}</p>}
        <div className="flex gap-2">
          {g && <button type="button" className="btn-secondary text-red-600" onClick={async () => { if (await confirmDelete(`그룹 '${g.name}'`, `/sales/groups/${g.id}`, '그룹의 글도 함께 지워집니다.')) onDeleted() }}>그룹 삭제</button>}
          <button type="button" className="btn-secondary ml-auto" onClick={onClose}>취소</button><button className="btn-primary" disabled={!f.name.trim()}>저장</button>
        </div>
      </form>
    </Modal>
  )
}

function Members({ g, canManage, onClose, onChange }) {
  const people = usePeople()
  const [uid, setUid] = useState('')
  const [error, setError] = useState('')
  const inGroup = new Set(g.members.map((m) => m.id))
  const act = async (path, method, body) => {
    setError('')
    try {
      onChange(await api(`/sales/groups/${g.id}/${path}`, { method, body }))
      setUid('')
    } catch (e) {
      setError(e.message)
    }
  }
  return (
    <Modal title={`${g.name} 멤버`} onClose={onClose}>
      {error && <p className="mb-2 text-sm text-red-600">{error}</p>}
      <ul className="mb-3 divide-y rounded border" style={{ borderColor: 'var(--border)' }}>
        {g.members.map((m) => (
          <li key={m.id} className="flex items-center gap-2 px-3 py-2 text-[13.5px]">{m.name}{m.is_manager && <Badge cls="bg-blue-100 text-blue-800">관리자</Badge>}
            {canManage && <span className="ml-auto flex gap-3 text-[12px]">
              <button type="button" className="text-blue-700 hover:underline" onClick={() => act('members', 'PUT', { user_id: m.id, is_manager: !m.is_manager })}>{m.is_manager ? '관리자 해제' : '관리자로'}</button>
              <button type="button" className="text-red-600 hover:underline" onClick={() => act(`members/${m.id}`, 'DELETE')}>내보내기</button></span>}
          </li>
        ))}
      </ul>
      {canManage && <div className="flex gap-2"><select className="input" value={uid} onChange={(e) => setUid(e.target.value)}><option value="">넣을 사람</option>{people.filter((p) => !inGroup.has(p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
        <button type="button" className="btn-primary" disabled={!uid} onClick={() => act('members', 'PUT', { user_id: Number(uid), is_manager: false })}>멤버 추가</button></div>}
    </Modal>
  )
}
