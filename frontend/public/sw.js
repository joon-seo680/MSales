// M.SALES 앱(홈 화면 추가)용 서비스 워커. 화면·데이터는 항상 서버에서 새로 받고(캐시하지 않음),
// 서버에 닿지 않을 때만 '연결 안 됨' 안내를 보여 준다.
const OFFLINE = `<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>연결 안 됨</title></head><body style="font-family:sans-serif;padding:32px;color:#334155;text-align:center">
<h2 style="color:#2563eb">M.SALES 에 연결할 수 없습니다</h2>
<p>회사 망에 연결되어 있는지 확인한 뒤 다시 시도하세요.</p>
<button onclick="location.reload()" style="padding:10px 20px;border:0;border-radius:8px;background:#2563eb;color:#fff;font-size:16px">다시 시도</button>
</body></html>`

self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', (e) => {
  if (e.request.mode !== 'navigate') return
  e.respondWith(fetch(e.request).catch(() => new Response(OFFLINE, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })))
})
