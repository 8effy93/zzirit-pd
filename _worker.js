/**
 * 찌릿PD 통합 API 서버 (Cloudflare Worker)
 * 엔드포인트:
 *   GET  /api/health   -> 상태 및 키 존재 여부
 *   POST /api/generate -> Gemini API 서버 프록시 (모델 자동 폴백)
 *   POST /api/youtube  -> YouTube Data API v3 영상 정보 + 인기 댓글 최대 100개
 *   GET/POST /api/channel -> YouTube Data API v3 채널 정보 + 최근 업로드 12~15개
 */

const CORS_HEADERS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'GET, POST, OPTIONS',
  'access-control-allow-headers': 'content-type',
};

const MODEL_CHAIN = [
  'gemini-flash-latest',
  'gemini-3.1-flash-lite',
  'gemini-3-flash-preview',
  'gemini-flash-lite-latest',
];

const YT_CACHE_TTL = 900; // 초. 같은 채널을 반복 조회해도 할당량을 아끼도록 15분 캐시

/* ------------------------------------------------------------------
   v2.1 · IP 기반 간단 rate limit (Cache API)
   - 연타·매크로로 Gemini/YouTube 할당량이 타는 것을 막는다.
   - caches.default가 없는 환경(로컬 테스트)에서는 통과시킨다.
   ------------------------------------------------------------------ */
const RL_WINDOW = 60; // 초
const RL_CAP = { '/api/generate': 20, default: 60 };

async function rateLimit(request) {
  try {
    if (typeof caches === 'undefined' || !caches.default) return null;
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, '');
    if (path === '' || path === '/api/health') return null;
    const cap = RL_CAP[path] || RL_CAP.default;
    const ip = request.headers.get('cf-connecting-ip') || request.headers.get('x-forwarded-for') || 'anon';
    const bucket = Math.floor(Date.now() / 1000 / RL_WINDOW);
    const key = new Request('https://rate-limit.zzirit-pd.invalid/' + bucket + '/' + encodeURIComponent(String(ip).split(',')[0].trim()) + path, { method: 'GET' });
    const hit = await caches.default.match(key);
    const n = hit ? (parseInt(await hit.text(), 10) || 0) : 0;
    if (n >= cap) {
      const retryAfter = RL_WINDOW - (Math.floor(Date.now() / 1000) % RL_WINDOW);
      return { cap, retryAfter };
    }
    await caches.default.put(key, new Response(String(n + 1), { headers: { 'cache-control': 'max-age=' + (RL_WINDOW * 2) } }));
    return null;
  } catch (_) {
    return null;
  }
}

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      'content-type': 'application/json; charset=utf-8',
      'cache-control': 'no-store',
      ...CORS_HEADERS,
    },
  });
}

function extractVideoId(input) {
  const raw = String(input || '').trim();
  if (!raw) return '';
  if (/^[A-Za-z0-9_-]{11}$/.test(raw)) return raw;
  try {
    const u = new URL(raw);
    if (u.hostname.includes('youtu.be')) {
      return u.pathname.replace(/^\/+/, '').split('/')[0].slice(0, 11);
    }
    if (u.searchParams.get('v')) return u.searchParams.get('v').slice(0, 11);
    const m = u.pathname.match(/\/(?:shorts|embed|live|v)\/([A-Za-z0-9_-]{11})/);
    if (m) return m[1];
  } catch (_) {}
  const m2 = raw.match(/(?:v=|youtu\.be\/|\/shorts\/|\/live\/)([A-Za-z0-9_-]{11})/);
  return m2 ? m2[1] : '';
}

async function handleGenerate(request, env) {
  const apiKey = (env && env.GEMINI_API_KEY) || '';
  if (!apiKey) {
    return jsonResponse({ ok: false, code: 'no_server_key', error: '서버에 GEMINI_API_KEY가 없습니다.' }, 501);
  }
  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400);
  }

  const prompt = String(body.prompt || '').trim();
  if (!prompt) return jsonResponse({ ok: false, error: 'prompt가 비어 있습니다.' }, 400);
  if (prompt.length > 30000) return jsonResponse({ ok: false, error: '입력이 너무 깁니다.' }, 400);

  const preferred = String(body.model || '').trim();
  const candidates = MODEL_CHAIN.includes(preferred)
    ? [preferred, ...MODEL_CHAIN.filter((m) => m !== preferred)]
    : MODEL_CHAIN;

  const temperature = typeof body.temperature === 'number'
    ? Math.min(1.2, Math.max(0, body.temperature))
    : 0.72;

  let lastStatus = 500;
  let lastMsg = 'Gemini 호출 실패';

  for (const model of candidates) {
    const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(apiKey)}`;
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          contents: [{ parts: [{ text: prompt }] }],
          generationConfig: { temperature, maxOutputTokens: 2800 },
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        const text = (data?.candidates?.[0]?.content?.parts || [])
          .map((p) => p.text || '')
          .join('')
          .trim();
        if (text) {
          return jsonResponse({ ok: true, text, model, via: 'server' });
        }
      }
      lastStatus = res.status;
      lastMsg = data?.error?.message || `HTTP ${res.status}`;
      if (res.status !== 404 && res.status !== 429 && res.status !== 503) {
        break;
      }
    } catch (e) {
      lastStatus = 502;
      lastMsg = e.message || 'network error';
    }
  }
  return jsonResponse({ ok: false, error: lastMsg }, lastStatus >= 400 ? lastStatus : 502);
}

async function handleYoutube(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  if (!apiKey) {
    return jsonResponse({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
  }
  let rawUrl = '';
  if (request.method === 'GET') {
    const u = new URL(request.url);
    rawUrl = u.searchParams.get('url') || u.searchParams.get('videoId') || '';
  } else {
    let body;
    try {
      body = await request.json();
    } catch (_) {
      return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400);
    }
    rawUrl = body.url || body.videoId || '';
  }
  const videoId = extractVideoId(rawUrl);
  if (!videoId) {
    return jsonResponse({ ok: false, error: '올바른 유튜브 영상 URL이 아닙니다.' }, 400);
  }

  try {
    const vRes = await fetch(
      `https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics&id=${encodeURIComponent(videoId)}&key=${encodeURIComponent(apiKey)}`
    );
    const vData = await vRes.json().catch(() => ({}));
    if (!vRes.ok) {
      return jsonResponse({ ok: false, error: vData?.error?.message || `YouTube API ${vRes.status}` }, vRes.status);
    }
    const item = vData?.items?.[0];
    if (!item) return jsonResponse({ ok: false, error: '영상을 찾을 수 없습니다.' }, 404);

    const cRes = await fetch(
      `https://www.googleapis.com/youtube/v3/commentThreads?part=snippet&videoId=${encodeURIComponent(videoId)}&order=relevance&maxResults=100&textFormat=plainText&key=${encodeURIComponent(apiKey)}`
    );
    const cData = await cRes.json().catch(() => ({}));
    let comments = [];
    let commentsDisabled = false;
    if (cRes.ok && Array.isArray(cData.items)) {
      comments = cData.items
        .map((it) => (it?.snippet?.topLevelComment?.snippet?.textDisplay || '').replace(/\s+/g, ' ').trim())
        .filter(Boolean);
    } else if (cData?.error?.errors?.[0]?.reason === 'commentsDisabled') {
      commentsDisabled = true;
    }

    const sn = item.snippet || {};
    const st = item.statistics || {};
    const videoInfo = {
      videoId,
      title: sn.title || '',
      channelTitle: sn.channelTitle || '',
      publishedAt: (sn.publishedAt || '').slice(0, 10),
      viewCount: Number(st.viewCount || 0),
      likeCount: Number(st.likeCount || 0),
      commentCount: Number(st.commentCount || 0),
    };
    return jsonResponse({
      ok: true,
      video: videoInfo,
      ...videoInfo,
      comments,
      commentsDisabled,
    });
  } catch (e) {
    return jsonResponse({ ok: false, error: e.message || 'YouTube 수집 실패' }, 502);
  }
}

/* ------------------------------------------------------------------
   /api/channel — 채널 핸들/URL/ID → 채널 정보 + 최근 업로드 12~15개
   ------------------------------------------------------------------ */

function parseDuration(iso) {
  const m = String(iso || '').match(/^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/);
  if (!m) return 0;
  const d = parseInt(m[1] || '0', 10);
  const h = parseInt(m[2] || '0', 10);
  const mi = parseInt(m[3] || '0', 10);
  const s = parseInt(m[4] || '0', 10);
  return d * 86400 + h * 3600 + mi * 60 + s;
}

function fmtDuration(sec, iso) {
  if (!sec && iso === 'P0D') return '0:00';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${m}:${String(s).padStart(2, '0')}`;
}

/** 입력(핸들·URL·ID·채널명)을 YouTube 조회 조건으로 바꾼다. */
function parseChannelInput(rawInput) {
  const raw = String(rawInput || '').trim();
  const out = { id: '', handle: '', query: '', raw };
  if (!raw) return out;

  // 1) 순수 채널 ID
  if (/^UC[A-Za-z0-9_-]{22}$/.test(raw)) {
    out.id = raw;
    return out;
  }
  // 2) URL
  let path = '';
  try {
    const withProto = /^https?:\/\//i.test(raw) ? raw : 'https://' + raw;
    const u = new URL(withProto);
    if (/(^|\.)youtube\.com$|(^|\.)youtu\.be$/.test(u.hostname)) {
      path = decodeURIComponent(u.pathname || '');
    }
  } catch (_) {}

  if (path) {
    let m = path.match(/\/channel\/(UC[A-Za-z0-9_-]{22})/);
    if (m) { out.id = m[1]; return out; }
    m = path.match(/\/@([^/]+)/);
    if (m) { out.handle = '@' + m[1]; return out; }
    m = path.match(/\/(?:c|user)\/([^/]+)/);
    if (m) { out.query = m[1]; return out; }
  }

  // 3) @핸들
  if (/^@/.test(raw)) {
    out.handle = raw;
    return out;
  }
  // 4) 핸들만 적은 경우(영문·숫자·._-): 핸들로 먼저 시도하고, 실패하면 검색
  if (/^[A-Za-z0-9._-]{2,40}$/.test(raw)) {
    out.handle = '@' + raw;
    out.query = raw;
    return out;
  }
  // 5) 그 외는 채널명 검색
  out.query = raw;
  return out;
}

async function ytFetch(path, apiKey) {
  const res = await fetch(`https://www.googleapis.com/youtube/v3/${path}`, { cf: { cacheTtl: YT_CACHE_TTL } });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

async function handleChannel(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  if (!apiKey) {
    return jsonResponse({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
  }

  let input = '';
  let max = 15;
  if (request.method === 'GET') {
    const u = new URL(request.url);
    input = u.searchParams.get('handle') || u.searchParams.get('q') || u.searchParams.get('url') || u.searchParams.get('channel') || '';
    if (u.searchParams.get('max')) max = parseInt(u.searchParams.get('max'), 10) || 15;
  } else {
    let body;
    try {
      body = await request.json();
    } catch (_) {
      return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400);
    }
    input = body.handle || body.channel || body.url || body.q || '';
    if (body.max) max = parseInt(body.max, 10) || 15;
  }
  max = Math.max(6, Math.min(15, max));

  const spec = parseChannelInput(input);
  if (!spec.id && !spec.handle && !spec.query) {
    return jsonResponse({ ok: false, error: '채널 핸들(@이름), 채널 URL, 채널 ID 중 하나를 넣어 주세요.' }, 400);
  }

  const part = 'snippet,statistics,contentDetails,brandingSettings';
  const key = `&key=${encodeURIComponent(apiKey)}`;
  let channel = null;
  let lookup = '';
  let lastError = '';

  if (spec.id) {
    const r = await ytFetch(`channels?part=${part}&id=${encodeURIComponent(spec.id)}${key}`, apiKey);
    if (r.ok && r.data?.items?.[0]) { channel = r.data.items[0]; lookup = 'id'; }
    else if (!r.ok) lastError = r.data?.error?.message || `YouTube API ${r.status}`;
  }
  if (!channel && spec.handle) {
    const h = spec.handle.replace(/^@/, '');
    // 1) forHandle (정확한 핸들) → 2) forUsername(옛 사용자명) → 3) 이름 검색
    const r = await ytFetch(`channels?part=${part}&forHandle=${encodeURIComponent('@' + h)}${key}`, apiKey);
    if (r.ok && r.data?.items?.[0]) { channel = r.data.items[0]; lookup = 'handle'; }
    else if (!r.ok) lastError = r.data?.error?.message || `YouTube API ${r.status}`;
    if (!channel) {
      const r2 = await ytFetch(`channels?part=${part}&forUsername=${encodeURIComponent(h)}${key}`, apiKey);
      if (r2.ok && r2.data?.items?.[0]) { channel = r2.data.items[0]; lookup = 'username'; }
    }
    if (!channel && !spec.query) spec.query = h;
  }
  if (!channel && spec.query) {
    const s = await ytFetch(
      `search?part=snippet&type=channel&maxResults=1&q=${encodeURIComponent(spec.query)}${key}`,
      apiKey
    );
    const cid = s.data?.items?.[0]?.id?.channelId || s.data?.items?.[0]?.snippet?.channelId || '';
    if (cid) {
      const r = await ytFetch(`channels?part=${part}&id=${encodeURIComponent(cid)}${key}`, apiKey);
      if (r.ok && r.data?.items?.[0]) { channel = r.data.items[0]; lookup = 'search'; }
    }
    if (!channel) lastError = lastError || (s.data?.error?.message || '채널을 찾지 못했습니다.');
  }

  if (!channel) {
    return jsonResponse({
      ok: false,
      code: 'channel_not_found',
      error: lastError || '채널을 찾지 못했습니다. @핸들 또는 youtube.com/@핸들 주소로 다시 시도해 주세요.',
      lookup,
    }, 404);
  }

  const sn = channel.snippet || {};
  const st = channel.statistics || {};
  const cd = channel.contentDetails || {};
  const uploads = cd?.relatedPlaylists?.uploads || '';

  const channelInfo = {
    id: channel.id || '',
    title: sn.title || '',
    handle: sn.customUrl ? (String(sn.customUrl).startsWith('@') ? sn.customUrl : '@' + sn.customUrl) : (spec.handle || ''),
    description: (sn.description || '').slice(0, 500),
    publishedAt: (sn.publishedAt || '').slice(0, 10),
    country: sn.country || '',
    thumbnail: sn?.thumbnails?.medium?.url || sn?.thumbnails?.default?.url || '',
    subscribers: st.hiddenSubscriberCount ? null : Number(st.subscriberCount || 0),
    views: Number(st.viewCount || 0),
    videoCount: Number(st.videoCount || 0),
    keywords: (channel.brandingSettings?.channel?.keywords || '').slice(0, 300),
  };

  const videos = [];
  if (uploads) {
    const pi = await ytFetch(
      `playlistItems?part=snippet,contentDetails&maxResults=${Math.min(50, max + 2)}&playlistId=${encodeURIComponent(uploads)}${key}`,
      apiKey
    );
    const items = (pi.data?.items || []).filter((it) => it?.contentDetails?.videoId);
    const ids = items.map((it) => it.contentDetails.videoId).slice(0, max);
    if (ids.length) {
      const vr = await ytFetch(
        `videos?part=snippet,contentDetails,statistics&id=${ids.map(encodeURIComponent).join(',')}${key}`,
        apiKey
      );
      const vmap = {};
      (vr.data?.items || []).forEach((v) => { vmap[v.id] = v; });
      ids.forEach((id) => {
        const v = vmap[id];
        if (!v) return;
        const vst = v.statistics || {};
        const sec = parseDuration(v.contentDetails?.duration);
        videos.push({
          videoId: id,
          url: 'https://www.youtube.com/watch?v=' + id,
          title: v.snippet?.title || '',
          publishedAt: (v.snippet?.publishedAt || '').slice(0, 10),
          duration: sec,
          durationLabel: fmtDuration(sec, v.contentDetails?.duration),
          views: Number(vst.viewCount || 0),
          likes: Number(vst.likeCount || 0),
          comments: Number(vst.commentCount || 0),
        });
      });
    }
  }

  const views = videos.map((v) => v.views);
  const avg = views.length ? Math.round(views.reduce((a, b) => a + b, 0) / views.length) : 0;
  const sorted = views.slice().sort((a, b) => a - b);
  const median = sorted.length
    ? (sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : Math.round((sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2))
    : 0;
  const totalLikes = videos.reduce((a, v) => a + v.likes, 0);
  const totalComments = videos.reduce((a, v) => a + v.comments, 0);
  const totalViews = videos.reduce((a, v) => a + v.views, 0);

  return jsonResponse({
    ok: true,
    handled: lookup,
    channel: channelInfo,
    videos,
    stats: {
      sampleSize: videos.length,
      avgViews: avg,
      medianViews: median,
      maxViews: views.length ? Math.max(...views) : 0,
      minViews: views.length ? Math.min(...views) : 0,
      likeRate: totalViews ? +(totalLikes / totalViews * 100).toFixed(2) : 0,
      commentRate: totalViews ? +(totalComments / totalViews * 100).toFixed(2) : 0,
      avgDuration: videos.length ? Math.round(videos.reduce((a, v) => a + v.duration, 0) / videos.length) : 0,
      source: 'youtube-data-api',
      fetchedAt: new Date().toISOString(),
    },
  });
}

/** API 라우터 — Worker와 Pages(_worker.js) 양쪽에서 같은 함수를 쓴다. */
async function handleApi(request, env) {
  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: CORS_HEADERS });
  }
  const url = new URL(request.url);
  const path = url.pathname.replace(/\/+$/, '');

  const rl = await rateLimit(request);
  if (rl) {
    const res = jsonResponse({
      ok: false,
      code: 'rate_limited',
      error: '요청이 잠깐 몰렸습니다. ' + rl.retryAfter + '초 뒤에 다시 시도해 주세요. (같은 네트워크에서 분당 ' + rl.cap + '회까지)',
      retryAfter: rl.retryAfter,
    }, 429);
    res.headers.set('retry-after', String(rl.retryAfter));
    return res;
  }

  if (request.method === 'GET' && (path === '' || path === '/api/health' || path === '/api/generate')) {
    return jsonResponse({
      ok: true,
      service: 'zzirit-pd-api',
      version: '2.1',
      hasKey: Boolean(env && env.GEMINI_API_KEY),
      hasYoutubeKey: Boolean(env && env.YOUTUBE_API_KEY),
      models: MODEL_CHAIN,
      endpoints: ['/api/health', '/api/generate', '/api/youtube', '/api/channel'],
      rateLimit: { windowSec: RL_WINDOW, generatePerMinute: RL_CAP['/api/generate'], otherPerMinute: RL_CAP.default },
    });
  }
  if (request.method === 'POST' && path === '/api/generate') {
    return handleGenerate(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/youtube') {
    return handleYoutube(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/channel') {
    return handleChannel(request, env);
  }
  return jsonResponse({ ok: false, error: 'Not Found' }, 404);
}

/* ============================================================
   Cloudflare Pages (Advanced mode) 엔트리
   - /api/* 는 위 API 라우터가 처리
   - 그 밖의 요청은 정적 자산(env.ASSETS)으로 그대로 넘긴다
   ============================================================ */
export default {
  async fetch(request, env, ctx) {
    let url;
    try { url = new URL(request.url); } catch (_) { return env.ASSETS.fetch(request); }
    if (url.pathname === '/api' || url.pathname.startsWith('/api/')) {
      return handleApi(request, env);
    }
    return env.ASSETS.fetch(request);
  },
};
