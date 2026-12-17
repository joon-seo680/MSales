export { fmtDateTime, thisMonth, todayStr as today } from './time'

export const TOKEN_KEY = 'erp_token'

// 로그인 중 401 → 로그인 화면으로 보내는 대신 화면 잠금 (auth.jsx 가 등록)
let onUnauthorized = null
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }
// 저장 안 한 입력이 있는지 (화면 잠금 경고용): 입력하면 true, 저장(GET 아닌 요청 성공)하면 false
export const draft = { dirty: false }

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

// 저장 버튼 두 번 누르기 방지: 같은 저장 요청(주소·내용이 같음)이 처리 중이면 두 번째는 보내지 않고 무시한다.
// (두 번째 호출은 끝나지 않는 약속을 받으므로 그 뒤 처리 — 알림·목록 추가 등 — 가 두 번 일어나지 않음)
const inFlight = new Set()

export function api(path, opts = {}) {
  const method = opts.method ?? 'GET'
  if (method === 'GET') return request(path, opts)
  const key = `${method} ${path} ${JSON.stringify(opts.params ?? null)} ${JSON.stringify(opts.body ?? null)}`
  if (inFlight.has(key)) return new Promise(() => {})
  inFlight.add(key)
  return request(path, opts).finally(() => inFlight.delete(key))
}

async function request(path, { method = 'GET', body, params } = {}) {
  let url = `/api${path}`
  if (params) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
    )
    if ([...qs].length) url += `?${qs}`
  }
  const headers = { 'Content-Type': 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const res = await fetch(url, { method, headers, body: body ? JSON.stringify(body) : undefined })
  if (res.status === 401 && path !== '/auth/login') {
    setToken(null)
    if (onUnauthorized) {
      onUnauthorized()
      throw new Error('로그인 시간이 지났습니다. 다시 로그인한 뒤 한 번 더 해 주세요.')
    }
    window.location.href = '/login'
    return
  }
  const data = res.headers.get('content-type')?.includes('json') ? await res.json() : null
  if (!res.ok) {
    let msg = data?.detail ?? `오류 (${res.status})`
    if (Array.isArray(msg)) msg = msg.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join('\n')
    throw new Error(msg)
  }
  if (method !== 'GET') draft.dirty = false
  return data
}

export const MATERIAL_TYPES = { RM: '원자재', SF: '반제품', FG: '완제품', SV: '용역' }
export const ROLES = { admin: '관리자', production: '개발/생산', purchase: '구매/자재', accounting: '회계', sales: '영업' }
export const POSITIONS = { staff: '직원', executive: '임원' }

export const fmtQty = (v) => Number(v).toLocaleString('ko-KR', { maximumFractionDigits: 6 })

export const CURRENCIES = ['KRW', 'USD', 'EUR', 'JPY', 'CNY']

export const fmtMoney = (v, cur = 'KRW') =>
  Number(v ?? 0).toLocaleString('ko-KR', { maximumFractionDigits: cur === 'KRW' ? 0 : 4 })

// PDF 를 새 창 안에 끼워 넣어 보여 주기. 창 주소를 PDF 로 바꾸면 Acrobat 확장 프로그램이 가로채
// 한참 멈추거나 흐릿하게 나오므로, 브라우저에 든 PDF 보기가 바로 그리게 한다 (휴대폰은 끼워 넣기가 안 돼 쓰지 않음)
function showPdf(win, url, res) {
  const cd = res.headers.get('content-disposition') ?? ''
  const name = decodeURIComponent(cd.match(/filename\*=UTF-8''([^;]+)/i)?.[1] ?? cd.match(/filename="?([^";]+)/)?.[1] ?? '문서')
  const frame = win.document.createElement('iframe')
  frame.src = url
  frame.title = name
  frame.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;border:0'
  win.document.title = name
  win.document.body.replaceChildren(frame)
}

// 인증이 필요한 파일(PDF 등)을 새 창으로 열기.
// 누르자마자 새 창부터 띄우고 다 받으면 그 창에 보여 준다 (받는 동안 아무 반응이 없어 보이지 않게)
export async function openFile(path) {
  const win = window.open('', '_blank')
  if (win) {
    win.document.title = '불러오는 중'
    win.document.body.style.cssText = 'margin:0;display:grid;place-items:center;height:100vh;font:16px sans-serif;color:#666'
    win.document.body.textContent = '문서를 불러오는 중입니다…'
  }
  try {
    const res = await fetch(`/api${path}`, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (!res.ok) throw new Error(`파일을 열 수 없습니다 (${res.status})`)
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    if (win) {
      if (win.closed) return
      if (blob.type.includes('pdf') && navigator.pdfViewerEnabled && !window.matchMedia('(pointer: coarse)').matches) showPdf(win, url, res)
      else win.location.replace(url)
    } else window.open(url, '_blank')
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (e) {
    win?.close()
    throw e
  }
}

// 인증이 필요한 파일(엑셀 등) 내려받기
export async function downloadFile(path, params) {
  const qs = params ? new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null)) : ''
  const res = await fetch(`/api${path}${qs && [...qs].length ? `?${qs}` : ''}`, { headers: { Authorization: `Bearer ${getToken()}` } })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(data?.detail ?? `내려받기 실패 (${res.status})`)
  }
  const cd = res.headers.get('content-disposition') ?? ''
  const name = decodeURIComponent(cd.match(/filename\*=UTF-8''([^;]+)/)?.[1] ?? 'download.xlsx')
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

// 삭제 확인 후 DELETE 호출. 취소하면 false, 실패하면 오류 메시지 알림 후 false.
export async function confirmDelete(label, path, detail = '') {
  if (!window.confirm(`${label} 을(를) 삭제할까요?${detail ? `\n${detail}` : ''}\n삭제하면 되돌릴 수 없습니다. (삭제 내용은 변경이력에 남습니다)`)) return false
  try {
    return (await api(path, { method: 'DELETE' })) ?? true
  } catch (e) {
    alert(e.message)
    return false
  }
}

// 본문(JSON)을 보내고 파일로 받기 (화면 표 → 엑셀 등)
export async function downloadPost(path, body) {
  const res = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${getToken()}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : `내려받기 실패 (${res.status})`)
  }
  const cd = res.headers.get('content-disposition') ?? ''
  const name = decodeURIComponent(cd.match(/filename\*=UTF-8''([^;]+)/)?.[1] ?? 'download.xlsx')
  const url = URL.createObjectURL(await res.blob())
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}
