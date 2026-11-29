/**
 * Pages Function — /api/channel (참고용 사본)
 * Cloudflare Pages를 Git 빌드로 배포할 때 Pages Functions가 이 파일을 컴파일합니다.
 * 현재 zzirit-pd는 "직접 업로드" 배포라 컴파일되지 않으므로, 실제 서비스는
 * worker-api.js의 /api/channel을 사용합니다. 두 파일의 응답 형식은 같습니다.
 */
const CORS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'GET, POST, OPTIONS',
  'access-control-allow-headers': 'content-type',
};

function json(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...CORS },
  });
}

function parseChannelInput(rawInput) {
  const raw = String(rawInput || '').trim();
  const out = { id: '', handle: '', query: '' };
  if (!raw) return out;
  if (/^UC[A-Za-z0-9_-]{22}$/.test(raw)) { out.id = raw; return out; }
  let path = '';
  try {
    const u = new URL(/^https?:\/\//i.test(raw) ? raw : 'https://' + raw);
    if (/(^|\.)youtube\.com$|(^|\.)youtu\.be$/.test(u.hostname)) path = decodeURIComponent(u.pathname || '');
  } catch (_) {}
  if (path) {
    let m = path.match(/\/channel\/(UC[A-Za-z0-9_-]{22})/);
    if (m) { out.id = m[1]; return out; }
    m = path.match(/\/@([^/]+)/);
    if (m) { out.handle = '@' + m[1]; return out; }
    m = path.match(/\/(?:c|user)\/([^/]+)/);
    if (m) { out.query = m[1]; return out; }
  }
  if (/^@/.test(raw)) { out.handle = raw; return out; }
  if (/^[A-Za-z0-9._-]{2,40}$/.test(raw)) { out.handle = '@' + raw; out.query = raw; return out; }
  out.query = raw;
  return out;
}

function parseDuration(iso) {
  const m = String(iso || '').match(/^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/);
  if (!m) return 0;
  return (parseInt(m[1] || '0', 10) * 86400) + (parseInt(m[2] || '0', 10) * 3600) + (parseInt(m[3] || '0', 10) * 60) + parseInt(m[4] || '0', 10);
}
function fmtDur(sec) {
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
}

async function fetchJson(url) {
  const res = await fetch(url, { cf: { cacheTtl: 900 } });
  return { ok: res.ok, status: res.status, data: await res.json().catch(() => ({})) };
}

export async function onRequestGet(context) {
  const { request, env } = context;
  const u = new URL(request.url);
  return handle(
    u.searchParams.get('handle') || u.searchParams.get('q') || u.searchParams.get('url') || u.searchParams.get('channel') || '',
    parseInt(u.searchParams.get('max'), 10) || 15,
    env
  );
}

export async function onRequestPost(context) {
  const { request, env } = context;
  let body = {};
  try { body = await request.json(); } catch (_) { return json({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400); }
  return handle(body.handle || body.channel || body.url || body.q || '', parseInt(body.max, 10) || 15, env);
}

export async function onRequestOptions() {
  return new Response(null, { status: 204, headers: CORS });
}

async function handle(input, max, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  if (!apiKey) return json({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
  max = Math.max(6, Math.min(15, max || 15));
  const spec = parseChannelInput(input);
  if (!spec.id && !spec.handle && !spec.query) {
    return json({ ok: false, error: '채널 핸들(@이름), 채널 URL, 채널 ID 중 하나를 넣어 주세요.' }, 400);
  }
  const part = 'snippet,statistics,contentDetails,brandingSettings';
  const key = `&key=${encodeURIComponent(apiKey)}`;
  let channel = null, lastError = '';
  if (spec.id) {
    const r = await fetchJson(`https://www.googleapis.com/youtube/v3/channels?part=${part}&id=${encodeURIComponent(spec.id)}${key}`);
    if (r.ok && r.data?.items?.[0]) channel = r.data.items[0]; else lastError = r.data?.error?.message || `YouTube API ${r.status}`;
  }
  if (!channel && spec.handle) {
    const h = spec.handle.replace(/^@/, '');
    const r = await fetchJson(`https://www.googleapis.com/youtube/v3/channels?part=${part}&forHandle=${encodeURIComponent('@' + h)}${key}`);
    if (r.ok && r.data?.items?.[0]) channel = r.data.items[0]; else if (!r.ok) lastError = r.data?.error?.message || `YouTube API ${r.status}`;
    if (!channel && !spec.query) spec.query = h;
  }
  if (!channel && spec.query) {
    const s = await fetchJson(`https://www.googleapis.com/youtube/v3/search?part=snippet&type=channel&maxResults=1&q=${encodeURIComponent(spec.query)}${key}`);
    const cid = s.data?.items?.[0]?.id?.channelId || s.data?.items?.[0]?.snippet?.channelId || '';
    if (cid) {
      const r = await fetchJson(`https://www.googleapis.com/youtube/v3/channels?part=${part}&id=${encodeURIComponent(cid)}${key}`);
      if (r.ok && r.data?.items?.[0]) channel = r.data.items[0];
    }
    if (!channel) lastError = lastError || '채널을 찾지 못했습니다.';
  }
  if (!channel) return json({ ok: false, code: 'channel_not_found', error: lastError || '채널을 찾지 못했습니다.' }, 404);

  const sn = channel.snippet || {}, st = channel.statistics || {};
  const uploads = channel.contentDetails?.relatedPlaylists?.uploads || '';
  const channelInfo = {
    id: channel.id, title: sn.title || '',
    handle: sn.customUrl ? (String(sn.customUrl).startsWith('@') ? sn.customUrl : '@' + sn.customUrl) : (spec.handle || ''),
    description: (sn.description || '').slice(0, 500),
    publishedAt: (sn.publishedAt || '').slice(0, 10), country: sn.country || '',
    thumbnail: sn?.thumbnails?.medium?.url || '', subscribers: st.hiddenSubscriberCount ? null : Number(st.subscriberCount || 0),
    views: Number(st.viewCount || 0), videoCount: Number(st.videoCount || 0),
    keywords: (channel.brandingSettings?.channel?.keywords || '').slice(0, 300),
  };
  const videos = [];
  if (uploads) {
    const pi = await fetchJson(`https://www.googleapis.com/youtube/v3/playlistItems?part=snippet,contentDetails&maxResults=${Math.min(50, max + 2)}&playlistId=${encodeURIComponent(uploads)}${key}`);
    const ids = (pi.data?.items || []).map((it) => it?.contentDetails?.videoId).filter(Boolean).slice(0, max);
    if (ids.length) {
      const vr = await fetchJson(`https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails,statistics&id=${ids.map(encodeURIComponent).join(',')}${key}`);
      const map = {};
      (vr.data?.items || []).forEach((v) => { map[v.id] = v; });
      ids.forEach((id) => {
        const v = map[id];
        if (!v) return;
        const sec = parseDuration(v.contentDetails?.duration);
        videos.push({
          videoId: id, url: 'https://www.youtube.com/watch?v=' + id,
          title: v.snippet?.title || '', publishedAt: (v.snippet?.publishedAt || '').slice(0, 10),
          duration: sec, durationLabel: fmtDur(sec),
          views: Number(v.statistics?.viewCount || 0), likes: Number(v.statistics?.likeCount || 0), comments: Number(v.statistics?.commentCount || 0),
        });
      });
    }
  }
  const views = videos.map((v) => v.views);
  const avg = views.length ? Math.round(views.reduce((a, b) => a + b, 0) / views.length) : 0;
  const sorted = views.slice().sort((a, b) => a - b);
  const median = sorted.length ? (sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : Math.round((sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2)) : 0;
  const totalViews = videos.reduce((a, v) => a + v.views, 0);
  return json({
    ok: true, channel: channelInfo, videos,
    stats: {
      sampleSize: videos.length, avgViews: avg, medianViews: median,
      maxViews: views.length ? Math.max(...views) : 0, minViews: views.length ? Math.min(...views) : 0,
      likeRate: totalViews ? +(videos.reduce((a, v) => a + v.likes, 0) / totalViews * 100).toFixed(2) : 0,
      commentRate: totalViews ? +(videos.reduce((a, v) => a + v.comments, 0) / totalViews * 100).toFixed(2) : 0,
      avgDuration: videos.length ? Math.round(videos.reduce((a, v) => a + v.duration, 0) / videos.length) : 0,
      source: 'youtube-data-api', fetchedAt: new Date().toISOString(),
    },
  });
}
