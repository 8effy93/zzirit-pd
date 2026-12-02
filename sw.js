/* ============================================================
   찌릿PD (ZZIRIT PD) — Service Worker
   앱 셸(index.html · manifest · 아이콘)을 캐시해서 비행기모드에서도
   도구 10개가 그대로 열리게 한다. 생성형 AI(Gemini) 호출과 그 응답은
   절대 캐시하지 않고 네트워크로만 보낸다.
   ============================================================ */
const VERSION = 'zziritpd-3.6.2';
const SHELL_CACHE = VERSION + '-shell';
const RUNTIME_CACHE = VERSION + '-runtime';

const SHELL = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icons/icon-192.png',
  './icons/icon-512.png',
  './icons/icon-maskable-192.png',
  './icons/icon-maskable-512.png',
  './icons/apple-touch-icon.png'
];

/* 설치: 앱 셸 프리캐시. 한 파일이 없더라도 설치는 실패하지 않게 한다. */
self.addEventListener('install', event => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL_CACHE);
    await Promise.all(SHELL.map(async url => {
      try {
        const res = await fetch(new Request(url, { cache: 'reload' }));
        if (res && res.ok) await cache.put(url, res.clone());
      } catch (err) {
        /* 오프라인 설치 등: 있는 것만 캐시하고 넘어간다 */
      }
    }));
    await self.skipWaiting();
  })());
});

/* 활성화: 이전 버전 캐시 정리 후 바로 제어권을 잡는다. */
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys
      .filter(k => k !== SHELL_CACHE && k !== RUNTIME_CACHE)
      .map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});

function isCacheable(request, url) {
  if (request.method !== 'GET') return false;
  if (url.origin !== self.location.origin) return false;      // Gemini 등 외부 API 제외
  if (url.pathname.endsWith('/sw.js')) return false;          // 워커 자신은 캐시 대상 아님
  if (request.headers.get('range')) return false;             // 부분 요청 제외
  if (url.pathname.startsWith('/api/')) return false;
  return true;
}

/* 내비게이션: 네트워크 우선(2.5초), 실패하면 캐시된 앱 셸로 폴백. */
async function handleNavigation(event, request) {
  const cache = await caches.open(SHELL_CACHE);
  try {
    const fresh = await Promise.race([
      fetch(request),
      new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), 2500))
    ]);
    if (fresh && fresh.ok) cache.put('./index.html', fresh.clone()).catch(() => {});
    return fresh;
  } catch (err) {
    const cached = await cache.match(request, { ignoreSearch: true });
    return cached
      || (await cache.match('./index.html'))
      || (await cache.match('./'))
      || new Response(
        '<!doctype html><meta charset="utf-8"><title>찌릿PD · 오프라인</title>'
        + '<body style="font-family:system-ui;background:#0D0E12;color:#EDEFF3;display:grid;place-items:center;height:100vh;margin:0">'
        + '<div style="text-align:center;line-height:1.7"><b>찌릿PD</b><br>'
        + '아직 오프라인 캐시가 준비되지 않았습니다.<br>인터넷에 한 번 연결해 주세요.</div></body>',
        { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
      );
  }
}

/* 그 밖의 같은 출처 자원: 캐시 우선 + 백그라운드 갱신(stale-while-revalidate). */
async function handleAsset(event, request) {
  const cache = await caches.open(RUNTIME_CACHE);
  const cached = await cache.match(request);
  const network = fetch(request)
    .then(res => {
      if (res && res.ok && res.type === 'basic') cache.put(request, res.clone()).catch(() => {});
      return res;
    })
    .catch(() => null);
  if (cached) { event.waitUntil(network); return cached; }
  const res = await network;
  return res || Response.error();
}

self.addEventListener('fetch', event => {
  const request = event.request;
  let url;
  try { url = new URL(request.url); } catch (err) { return; }

  if (request.mode === 'navigate') {
    event.respondWith(handleNavigation(event, request));
    return;
  }
  if (!isCacheable(request, url)) return;   // 브라우저 기본 동작(네트워크 직행)
  event.respondWith(handleAsset(event, request));
});

/* 새 워커로 즉시 교체하고 싶을 때 페이지에서 쏘는 신호 */
self.addEventListener('message', event => {
  if (event.data === 'SKIP_WAITING') self.skipWaiting();
});
