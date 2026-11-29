/* ============================================================
   찌릿PD · YouTube 데이터 수집 (Cloudflare Pages Function)
   GET  /api/youtube?url=https://youtu.be/VIDEO_ID
   GET  /api/youtube?id=VIDEO_ID
   POST /api/youtube  { url } 또는 { id }

   YOUTUBE_API_KEY(YouTube Data API v3)로
   - 영상 제목·채널명·조회수·댓글 수
   - 인기 댓글 최대 100개
   를 가져옵니다. 할당량은 videos.list 1 + commentThreads.list 1 = 호출당 2 units.

   키가 없으면 501 → 프론트엔드는 수동 붙여넣기로 폴백합니다.
   ============================================================ */

const API = 'https://www.googleapis.com/youtube/v3';
const MAX_COMMENTS = 100;

function json(body, status, cache) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': cache || 'no-store'
    }
  });
}

function safeMessage(msg, key) {
  const s = String(msg || '알 수 없는 오류');
  return key ? s.split(key).join('***') : s;
}

function parseVideoId(input) {
  const t = String(input || '').trim();
  if (!t) return '';
  const m = t.match(/(?:youtu\.be\/|\/shorts\/|\/embed\/|\/live\/|[?&]v=)([A-Za-z0-9_-]{11})/);
  if (m) return m[1];
  if (/^[A-Za-z0-9_-]{11}$/.test(t)) return t;
  return '';
}

async function readInput(request) {
  const url = new URL(request.url);
  let raw = url.searchParams.get('url') || url.searchParams.get('id') || '';
  if (!raw && request.method === 'POST') {
    try {
      const body = await request.json();
      raw = (body && (body.url || body.id)) || '';
    } catch (err) {
      raw = '';
    }
  }
  return String(raw || '');
}

async function handle(request, env) {
  const key = env && env.YOUTUBE_API_KEY;
  if (!key) {
    return json({
      ok: false,
      code: 'no-server-key',
      error: '서버에 YOUTUBE_API_KEY가 없습니다. Cloudflare Pages → Settings → Environment variables에서 추가하세요.'
    }, 501);
  }

  const raw = await readInput(request);
  const videoId = parseVideoId(raw);
  if (!videoId) {
    return json({
      ok: false,
      code: 'bad-url',
      error: '유튜브 영상 URL 또는 11자리 videoId가 필요합니다. 예: https://youtu.be/dQw4w9WgXcQ'
    }, 400);
  }

  let vRes;
  try {
    vRes = await fetch(API + '/videos?part=snippet,statistics,contentDetails&id=' + encodeURIComponent(videoId) + '&key=' + encodeURIComponent(key));
  } catch (err) {
    return json({ ok: false, code: 'upstream-network', error: 'YouTube API에 연결하지 못했습니다.' }, 502);
  }

  const vText = await vRes.text();
  let vData = {};
  try { vData = JSON.parse(vText); } catch (err) { vData = {}; }

  if (!vRes.ok) {
    const reason = (vData.error && vData.error.errors && vData.error.errors[0] && vData.error.errors[0].reason) || '';
    const msg = safeMessage((vData.error && vData.error.message) || ('YouTube HTTP ' + vRes.status), key);
    if (vRes.status === 403 && reason === 'quotaExceeded') {
      return json({ ok: false, code: 'quota-exceeded', error: 'YouTube API 일일 할당량을 모두 사용했습니다. 내일 다시 시도하세요.' }, 429);
    }
    return json({ ok: false, code: 'youtube-' + vRes.status, error: msg }, vRes.status === 404 ? 404 : 502);
  }

  const item = (vData.items || [])[0];
  if (!item) {
    return json({
      ok: false,
      code: 'not-found',
      error: '영상을 찾을 수 없습니다. 비공개·삭제·지역 제한 영상일 수 있습니다.'
    }, 404);
  }

  const sn = item.snippet || {};
  const st = item.statistics || {};
  const video = {
    id: videoId,
    title: sn.title || '',
    channelTitle: sn.channelTitle || '',
    channelId: sn.channelId || '',
    publishedAt: sn.publishedAt || '',
    description: String(sn.description || '').slice(0, 400),
    tags: Array.isArray(sn.tags) ? sn.tags.slice(0, 15) : [],
    viewCount: st.viewCount != null ? Number(st.viewCount) : null,
    likeCount: st.likeCount != null ? Number(st.likeCount) : null,
    commentCount: st.commentCount != null ? Number(st.commentCount) : null,
    duration: (item.contentDetails && item.contentDetails.duration) || '',
    thumbnail: (sn.thumbnails && (sn.thumbnails.maxres || sn.thumbnails.high || sn.thumbnails.medium) || {}).url || ''
  };

  const comments = [];
  let commentsDisabled = false;
  let commentError = '';

  try {
    const cRes = await fetch(API + '/commentThreads?part=snippet&videoId=' + encodeURIComponent(videoId) +
      '&maxResults=' + MAX_COMMENTS + '&order=relevance&textFormat=plainText&key=' + encodeURIComponent(key));
    const cText = await cRes.text();
    let cData = {};
    try { cData = JSON.parse(cText); } catch (err) { cData = {}; }

    if (!cRes.ok) {
      const reason = (cData.error && cData.error.errors && cData.error.errors[0] && cData.error.errors[0].reason) || '';
      if (reason === 'commentsDisabled' || cRes.status === 403) commentsDisabled = true;
      else if (cRes.status === 429 || reason === 'quotaExceeded') commentError = 'quota-exceeded';
      else commentError = safeMessage((cData.error && cData.error.message) || ('HTTP ' + cRes.status), key);
    } else {
      (cData.items || []).forEach(thread => {
        const s = (thread.snippet && thread.snippet.topLevelComment && thread.snippet.topLevelComment.snippet) || {};
        const text = String(s.textDisplay || s.textOriginal || '').replace(/\s+/g, ' ').trim();
        if (!text) return;
        comments.push({
          text,
          author: s.authorDisplayName || '',
          likeCount: s.likeCount != null ? Number(s.likeCount) : 0,
          publishedAt: s.publishedAt || ''
        });
      });
    }
  } catch (err) {
    commentError = '댓글을 가져오지 못했습니다.';
  }

  const limited = comments.slice(0, MAX_COMMENTS);

  return json({
    ok: true,
    video,
    comments: limited.map(c => c.text),
    commentDetails: limited,
    commentsDisabled,
    commentError: commentError || null,
    fetchedAt: new Date().toISOString(),
    quotaNote: 'videos.list 1 + commentThreads.list 1 = 약 2 units 사용'
  }, 200, 'public, max-age=120');
}

export async function onRequestGet(context) {
  return handle(context.request, context.env);
}

export async function onRequestPost(context) {
  return handle(context.request, context.env);
}

export async function onRequestOptions() {
  return new Response(null, {
    status: 204,
    headers: { 'Allow': 'GET, POST, OPTIONS' }
  });
}
