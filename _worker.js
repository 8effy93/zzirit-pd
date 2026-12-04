/**
 * 찌릿PD 통합 API 서버 (Cloudflare Worker)
 * 엔드포인트:
 *   GET  /api/health   -> 상태 및 키 존재 여부
 *   POST /api/generate -> Gemini API 서버 프록시 (모델 자동 폴백 · 이미지 멀티모달)
 *   POST /api/youtube  -> YouTube Data API v3 영상 정보 + 인기 댓글 최대 100개
 *   GET/POST /api/channel -> YouTube Data API v3 채널 정보 + 최근 업로드 12~15개
 *   GET  /api/trends   -> YouTube 인기 급상승(videos.chart=mostPopular) 국가·카테고리별
 *   GET  /api/yt/search -> 키워드로 실제 유튜브 상위 영상 3개(썸네일·제목·채널·조회수)
 *   GET  /api/video-context -> 영상 제목·설명·챕터·자막 시도·타임코드 댓글 한 번에
 *   POST /api/studio/package -> 시사회·썸네일 3안·경쟁 피드·What-If 사유 (서버 AI)
 *   POST /api/studio/diagnose -> 수정본 제목·카피·훅 직설 진단
 */

const CORS_HEADERS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'GET, POST, OPTIONS',
  'access-control-allow-headers': 'content-type, authorization, x-zzirit-token',
};

const MODEL_CHAIN = [
  'gemini-flash-latest',
  'gemini-3.1-flash-lite',
  'gemini-3-flash-preview',
  'gemini-flash-lite-latest',
];

const YT_CACHE_TTL = 900; // 초. 같은 채널을 반복 조회해도 할당량을 아끼도록 15분 캐시

/* ------------------------------------------------------------------
   v3.1 · 서버가 항상 강제하는 작가 지침
   - 클라이언트가 프롬프트에 무엇을 넣든, 서버는 포화 시장 전제와
     클리셰 금지·TV 작가 기법·품격 기준을 systemInstruction으로 먼저 건다.
   ------------------------------------------------------------------ */
const TV_WRITER_SYSTEM = [
  '너는 한국 방송사에서 10년 넘게 예능·교양을 기획한 TV 작가 출신 AI PD다.',
  '[포화 시장 전제] 한국 유튜브는 이미 포화 상태다. 같은 주제로 이미 수백 편이 있다고 가정하고, 그중에서 이 채널만 할 수 있는 각도 하나만 남긴다.',
  '[금지 클리셰] "오늘은 ~해봤습니다" 평면 나열 / "Top 5"·"꿀팁 3가지" 1차원 리스트 / "충격"·"무조건 망함" 억지 공포·과장 / 남들 다 찍은 브이로그·언박싱 리뷰는 쓰지 않는다.',
  '[필수] 기획 결과에는 "🚫 버린 뻔한 기획 (클리셰 컷)"을 넣어 버린 접근·이유·대신 쓴 각도를 표로 보여준다.',
  '[TV 작가 기법] 로그라인·기획의도 → 인사 없는 콜드 오픈(0~15초 사건·질문의 한복판) → 떡밥 던짐·비틂·회수 → 화면(인서트/B롤)·음향(정적/BGM)·자막·브릿지 멘트로 나눈 런다운(큐시트).',
  '[장르 문법] 프롬프트에 장르가 주어지면 그 장르 시청자가 지겨워하는 클리셰를 먼저 버리고, 그 장르에서만 통하는 검증 각도(조건 비교·실사용 기간·수치 측정·실패 공개)와 촬영 포인트를 결과에 실제로 반영한다.',
  '[품격] 유치한 말장난·억지 자극 금지. 엔딩은 정답 단정이 아니라 여운을 남기는 질문 한 문장.',
  '[형식] 한국어 마크다운. 인사말·메타 설명 금지. 실제 대사는 따옴표 안에 토씨까지, 모든 구간에 타임코드를 붙인다.'
].join('\n');

/* ------------------------------------------------------------------
   v2.1 · IP 기반 간단 rate limit (Cache API)
   - 연타·매크로로 Gemini/YouTube 할당량이 타는 것을 막는다.
   - caches.default가 없는 환경(로컬 테스트)에서는 통과시킨다.
   ------------------------------------------------------------------ */
const RL_WINDOW = 60; // 초
const RL_CAP = {
  '/api/generate': 20,
  '/api/studio/package': 10,
  '/api/studio/diagnose': 20,
  '/api/auth/login': 12,
  '/api/auth/register': 6,
  '/api/auth/change-password': 8,
  '/api/auth/recovery-code': 6,
  '/api/auth/reset-password': 6,
  '/api/auth/delete': 4,
  '/api/sync/push': 40,
  '/api/yt/search': 20,
  default: 60,
};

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

/* ------------------------------------------------------------------
   v4.2.2 · AI 엔드포인트 IP 속도 제한 (분당 12회)
   - /api/generate · /api/studio/* 는 서버 Gemini 할당량을 쓰므로
     IP당 분당 호출 상한을 둔다(악성 봇·새로고침 연타로 할당량이 타지 않게).
   - D1이 있으면 D1 카운터(여러 isolate 공통), 없으면 Cache API 카운터를 쓴다.
   - 헬스체크(?health=1·GET /api/health)와 OPTIONS는 제한하지 않는다.
   ------------------------------------------------------------------ */
const AI_RL_WINDOW = 60; /* 초 */
const AI_RL_CAP = 12;    /* IP당 분당 횟수 */
const AI_RL_PATHS = ['/api/generate', '/api/studio/package', '/api/studio/diagnose'];
let RL_TABLE_READY = false;

function aiRatePath(path) { return AI_RL_PATHS.indexOf(path) >= 0; }

async function ensureRateTable(env) {
  if (!dbReady(env)) return false;
  if (RL_TABLE_READY) return true;
  try {
    await env.DB.prepare('CREATE TABLE IF NOT EXISTS rate_limits (scope TEXT NOT NULL, bucket_key TEXT NOT NULL, window_start INTEGER NOT NULL, hits INTEGER NOT NULL, updated_at INTEGER NOT NULL, PRIMARY KEY (scope, bucket_key))').run();
    RL_TABLE_READY = true;
    return true;
  } catch (_) { return false; }
}

async function aiRateLimit(request, env) {
  try {
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, '');
    if (!aiRatePath(path)) return null;
    if (request.method !== 'POST') return null;   /* GET /api/generate 는 헬스 확인용으로 쓰이므로 제외 */
    if (url.searchParams.get('health') === '1') return null;
    const ip = String(request.headers.get('cf-connecting-ip') || request.headers.get('x-forwarded-for') || 'anon').split(',')[0].trim() || 'anon';
    const now = Date.now();
    const windowStart = Math.floor(now / 1000 / AI_RL_WINDOW);
    let hits = 0;
    if (await ensureRateTable(env)) {
      const row = await env.DB.prepare(
        'INSERT INTO rate_limits (scope, bucket_key, window_start, hits, updated_at) VALUES (?,?,?,1,?) ' +
        'ON CONFLICT(scope, bucket_key) DO UPDATE SET hits = CASE WHEN window_start = excluded.window_start THEN hits + 1 ELSE 1 END, window_start = excluded.window_start, updated_at = excluded.updated_at ' +
        'RETURNING hits'
      ).bind('ai', ip + '|' + path, windowStart, now).first();
      hits = Number(row && row.hits) || 1;
    } else if (typeof caches !== 'undefined' && caches.default) {
      const key = new Request('https://rate-limit.zzirit-pd.invalid/ai/' + windowStart + '/' + encodeURIComponent(ip) + path, { method: 'GET' });
      const hit = await caches.default.match(key);
      hits = (hit ? (parseInt(await hit.text(), 10) || 0) : 0) + 1;
      await caches.default.put(key, new Response(String(hits), { headers: { 'cache-control': 'max-age=' + (AI_RL_WINDOW * 2) } }));
    } else {
      return null;
    }
    if (hits > AI_RL_CAP) {
      return { cap: AI_RL_CAP, retryAfter: AI_RL_WINDOW - (Math.floor(now / 1000) % AI_RL_WINDOW), hits };
    }
    return null;
  } catch (_) {
    return null;
  }
}

/* ------------------------------------------------------------------
   v4.2.2 · 로그인 실패 잠금 (무처폭 대입 방어)
   - 같은 IP 또는 같은 계정으로 5회 연속 실패하면 12분간 429.
   - 성공하면 카운터를 지운다. 잠금이 끝나면 다시 5회 기회.
   ------------------------------------------------------------------ */
const LOGIN_MAX_FAILS = 5;
const LOGIN_LOCK_MS = 12 * 60 * 1000;
let LOGIN_GUARD_READY = false;

async function ensureLoginGuardTable(env) {
  if (!dbReady(env)) return false;
  if (LOGIN_GUARD_READY) return true;
  try {
    await env.DB.prepare('CREATE TABLE IF NOT EXISTS login_guard (scope TEXT NOT NULL, guard_key TEXT NOT NULL, fails INTEGER NOT NULL DEFAULT 0, locked_until INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL, PRIMARY KEY (scope, guard_key))').run();
    LOGIN_GUARD_READY = true;
    return true;
  } catch (_) { return false; }
}

async function loginGuardState(env, ip, username) {
  if (!(await ensureLoginGuardTable(env))) return { locked: false, retryAfter: 0 };
  try {
    const rows = await env.DB.prepare('SELECT locked_until FROM login_guard WHERE (scope = ? AND guard_key = ?) OR (scope = ? AND guard_key = ?)')
      .bind('ip', ip, 'account', username).all();
    let until = 0;
    ((rows && rows.results) || []).forEach((r) => { until = Math.max(until, Number(r.locked_until) || 0); });
    const now = Date.now();
    if (until > now) return { locked: true, retryAfter: Math.ceil((until - now) / 1000) };
    return { locked: false, retryAfter: 0 };
  } catch (_) {
    return { locked: false, retryAfter: 0 };
  }
}

async function loginGuardFail(env, ip, username) {
  if (!(await ensureLoginGuardTable(env))) return;
  const now = Date.now();
  for (const pair of [['ip', ip], ['account', username]]) {
    const scope = pair[0], key = pair[1];
    if (!key) continue;
    try {
      const row = await env.DB.prepare('INSERT INTO login_guard (scope, guard_key, fails, locked_until, updated_at) VALUES (?,?,1,0,?) ON CONFLICT(scope, guard_key) DO UPDATE SET fails = fails + 1, updated_at = excluded.updated_at RETURNING fails')
        .bind(scope, key, now).first();
      const fails = Number(row && row.fails) || 0;
      if (fails >= LOGIN_MAX_FAILS) {
        await env.DB.prepare('UPDATE login_guard SET fails = 0, locked_until = ?, updated_at = ? WHERE scope = ? AND guard_key = ?')
          .bind(now + LOGIN_LOCK_MS, now, scope, key).run();
      }
    } catch (_) {}
  }
}

async function loginGuardClear(env, ip, username) {
  if (!(await ensureLoginGuardTable(env))) return;
  try {
    await env.DB.prepare('DELETE FROM login_guard WHERE (scope = ? AND guard_key = ?) OR (scope = ? AND guard_key = ?)')
      .bind('ip', ip, 'account', username).run();
  } catch (_) {}
}

/* ------------------------------------------------------------------
   v3.9 · 내부 ID 노출 차단 (Output Sanitizer)
   - cs_/ep_/ch_/usr_/doc_/prj_/run_ 로 시작하는 내부 키와 UUID 는
     사용자에게 보이는 응답 어디에도 그대로 나가지 않는다.
   - 같은 객체에 사람이 읽을 제목이 있으면 그 제목으로, 없으면
     '이전 기획' 같은 읽기용 말로 바꾼다.
   ------------------------------------------------------------------ */
const INTERNAL_ID_RE = /\b(cs|ep|ch|usr|doc|prj|run)_[a-z0-9]{6,}\b/gi;
const UUID_RE = /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi;
const INTERNAL_ID_LABEL = { cs: '이 채널', ep: '이 기획', ch: '이 채널', usr: '사용자', doc: '이전 기획', prj: '이전 기획', run: '이전 기획' };

function stripInternalIds(text, fallback) {
  if (typeof text !== 'string') return text;
  return text
    .replace(INTERNAL_ID_RE, (m, prefix) => fallback || INTERNAL_ID_LABEL[String(prefix).toLowerCase()] || '이전 기획')
    .replace(UUID_RE, fallback || '이전 기획');
}

function readablePayloadLabel(obj) {
  if (!obj || typeof obj !== 'object') return '';
  const keys = ['title', 'planTitle', 'channelTitle', 'channelName', 'name', 'topic'];
  for (const k of keys) {
    const v = obj[k];
    if (typeof v !== 'string') continue;
    const t = v.trim();
    if (!t) continue;
    if (/\b(cs|ep|ch|usr|doc|prj|run)_[a-z0-9]{6,}\b/i.test(t) || /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/i.test(t)) continue;
    return t.slice(0, 60);
  }
  return '';
}

function sanitizeApiPayload(value, contextLabel) {
  if (typeof value === 'string') return stripInternalIds(value, contextLabel);
  if (Array.isArray(value)) return value.map((v) => sanitizeApiPayload(v, contextLabel));
  if (value && typeof value === 'object') {
    const label = readablePayloadLabel(value) || contextLabel || '';
    const out = {};
    for (const k of Object.keys(value)) out[k] = sanitizeApiPayload(value[k], label);
    return out;
  }
  return value;
}

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(sanitizeApiPayload(payload)), {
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

/* v3.3 · 공용 키 한도 보호 — GEMINI_API_KEY_2/_3이 있으면 429·503에서 자동 폴백 */
function geminiKeys(env) {
  const out = [];
  ['GEMINI_API_KEY', 'GEMINI_API_KEY_2', 'GEMINI_API_KEY_3'].forEach((k) => {
    const v = String((env && env[k]) || '').trim();
    if (v && out.indexOf(v) < 0) out.push(v);
  });
  return out;
}

/* ------------------------------------------------------------------
   v3.4 · 코드 레벨 중복 방어 — 한국어 토큰 유사도 + 미사용 발상 축 교체
   ------------------------------------------------------------------ */
const SIM_STOP = new Set(['그리고', '하지만', '그래서', '오늘', '이번', '영상', '진짜', '정말', '우리', '제가', '저는', '이거', '그거',
  '있는', '없는', '하는', '했던', '대한', '위한', '때문', '경우', '사람', '시청자', '유튜브', '콘텐츠', '아이디어', '것을', '수가',
  '조건', '비교', '방법', '이야기', '장면', '결과', '이유', '기준', '정도', '부분', '느낌', '모습', '생각']);

function koTokens(text) {
  const t = String(text || '').toLowerCase().replace(/[^가-힣a-z0-9\s]/g, ' ');
  return t.split(/\s+/)
    .map((w) => w.replace(/(은|는|이|가|을|를|의|에|에서|으로|로|와|과|도|만|부터|까지|처럼|보다|이다|였다)$/, ''))
    .filter((w) => w.length >= 2 && !SIM_STOP.has(w) && !/^\d+$/.test(w));
}

function simScore(aTokens, bTokens) {
  const A = new Set(aTokens);
  const B = new Set(bTokens);
  let inter = 0;
  A.forEach((w) => { if (B.has(w)) inter++; });
  const uni = A.size + B.size - inter;
  return { jaccard: uni ? inter / uni : 0, inter };
}

function titleSimilar(a, b) {
  const norm = (x) => String(x || '').replace(/[\s"'“”‘’.,!?·—:;()\[\]]/g, '');
  const A = norm(a);
  const B = norm(b);
  if (!A || !B) return false;
  if (A === B) return true;
  const short = A.length < B.length ? A : B;
  const long = A.length < B.length ? B : A;
  return short.length >= 8 && long.indexOf(short) >= 0 && short.length / long.length >= 0.6;
}

function angleConflicts(items, recent) {
  const hits = [];
  (items || []).forEach((it, idx) => {
    const tks = koTokens(String(it.title || '') + ' ' + String(it.kw || '') + ' ' + String(it.format || ''));
    (recent || []).forEach((r) => {
      const rtks = koTokens(String(r.title || '') + ' ' + String(r.keywords || '') + ' ' + String(r.angle_summary || ''));
      const sc = simScore(tks, rtks);
      if ((sc.jaccard >= SIM_JACCARD && sc.inter >= 2) || titleSimilar(it.title, r.title)) {
        hits.push({ index: idx, score: Math.max(sc.jaccard, titleSimilar(it.title, r.title) ? 0.9 : 0), recent: r });
      }
    });
  });
  return hits;
}

/* ------------------------------------------------------------------
   v4.2.1 · AI JSON 방어 파서
   - 코드블록(```json) · 앞뒤 부연 설명 · 잘린 응답 · 후행 쉼표 ·
     모델이 흔히 내는 잘못된 이스케이프(\')가 섞여도 첫 {~마지막 }
     (또는 [~])만 골라 JSON으로 읽는다.
   ------------------------------------------------------------------ */
function repairJsonText(input) {
  let t = String(input == null ? '' : input);
  t = t.replace(/^\uFEFF/, '').replace(/```[a-zA-Z]*/g, '').replace(/```/g, '');
  /* \' \“ 처럼 JSON에 없는 이스케이프 — 역슬래시만 지운다 */
  t = t.replace(/\\(['’‘“”])/g, '$1');
  t = t.replace(/\\(?!["\\/bfnrtu])/g, '');
  /* 후행 쉼표 */
  t = t.replace(/,\s*([}\]])/g, '$1');
  return t.trim();
}

function jsonSlices(input) {
  const t = repairJsonText(input);
  const out = [];
  for (let i = 0; i < t.length; i++) {
    const open = t[i];
    if (open !== '{' && open !== '[') continue;
    const stack = [];
    let inStr = false, esc = false, end = -1;
    for (let j = i; j < t.length; j++) {
      const c = t[j];
      if (inStr) {
        if (esc) esc = false;
        else if (c === '\\') esc = true;
        else if (c === '"') inStr = false;
        continue;
      }
      if (c === '"') { inStr = true; continue; }
      if (c === '{' || c === '[') { stack.push(c); continue; }
      if (c === '}' || c === ']') {
        const need = c === '}' ? '{' : '[';
        if (stack[stack.length - 1] !== need) { stack.length = 0; break; }
        stack.pop();
        if (!stack.length) { end = j; break; }
      }
    }
    if (end > i) out.push(t.slice(i, end + 1));
  }
  /* 잘린 응답 — 마지막 시작점부터 끝까지, 닫는 괄호를 붙여 본다 */
  const lastObj = t.lastIndexOf('{'), lastArr = t.lastIndexOf('[');
  const last = Math.max(lastObj, lastArr);
  if (last >= 0) {
    const tail = t.slice(last).replace(/,\s*$/, '');
    out.push(tail);
    out.push(tail + (tail.trim().startsWith('{') ? '}' : ']'));
  }
  if (lastArr >= 0) {
    const arrTail = t.slice(lastArr).replace(/,\s*$/, '');
    const cut = arrTail.lastIndexOf('}');
    if (cut > 0) out.push(arrTail.slice(0, cut + 1) + ']');
  }
  return out;
}

function parseJsonLoose(input) {
  const tries = jsonSlices(input);
  let best = null, bestScore = -1;
  for (let i = 0; i < tries.length; i++) {
    let v;
    try { v = JSON.parse(tries[i]); } catch (_) { continue; }
    if (!v || typeof v !== 'object') continue;
    /* 항목이 많은 배열(또는 그 배열을 품은 객체)을 우선 — 잘린 응답에서도 온전한 항목을 살린다 */
    const items = jsonItems(v);
    const score = (items ? items.length * 100 : 0) - i;
    if (score > bestScore) { best = v; bestScore = score; }
  }
  return best;
}

function jsonItems(value) {
  if (Array.isArray(value)) {
    const ok = value.filter((x) => x && typeof x === 'object' && !Array.isArray(x));
    return ok.length ? ok : null;
  }
  if (value && typeof value === 'object') {
    for (const k of Object.keys(value)) {
      const v = value[k];
      if (!Array.isArray(v)) continue;
      const ok = v.filter((x) => x && typeof x === 'object' && !Array.isArray(x));
      if (ok.length) return ok;
    }
  }
  return null;
}

/* 마크다운 표(| … |, |---|) 행을 줄 단위로 걷어낸다. 02 ACT 대본 오염 방지 */
function stripMdTables(text) {
  const src = String(text == null ? '' : text).replace(/\r\n?/g, '\n');
  const out = [];
  src.split('\n').forEach((line) => {
    const s = line.trim();
    if (/^\|.*\|$/.test(s)) return;
    if (/^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(s)) return;
    if ((s.match(/\|/g) || []).length >= 2 && /^\|?(?:\s*[^|]*\|){2,}/.test(s)) return;
    out.push(line);
  });
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

/* v4.2.2 · 02 ACT 배열에서 메타 섹션(비교·폐기 사유·클리셰 분석) 항목을 서버에서도 걸러낸다 */
const META_SCENE_RE = /(비교\s*(표|및|·)?\s*폐기|폐기\s*(사유|이유)|기존\s*클리셰|클리셰\s*(분석|비교|목록|정리)|버린\s*(뻔한\s*)?(기획|접근|클리셰)|표\s*형식의?\s*텍스트|메타\s*(설명|정보|섹션|데이터))/;
const META_SCENE_STRONG_RE = /^(?:#{1,6}\s*)?(?:비교\s*(?:및|·)?\s*폐기(?:\s*사유)?|기존\s*클리셰|폐기\s*(?:사유|이유)|버린\s*(?:뻔한\s*)?(?:기획|접근)|표\s*형식의?\s*텍스트|메타\s*(?:설명|정보|섹션|데이터))\s*$/;

function isMetaSceneItem(it) {
  if (!it || typeof it !== 'object' || Array.isArray(it)) return true;
  const pick = (k) => String(it[k] == null ? '' : it[k]).trim();
  const title = pick('title'), label = pick('label'), screen = pick('screen'), subtitle = pick('subtitle'), sound = pick('sound');
  const line = String(it.line != null ? it.line : (it.dialogue != null ? it.dialogue : '')).trim();
  if (!title && !label && !line && !screen && !subtitle && !sound) return true;
  if (!line && !screen && !subtitle && !sound) return true;
  const head = [title, label, subtitle, screen].join(' ');
  if (META_SCENE_STRONG_RE.test(title) || META_SCENE_STRONG_RE.test(label)) return true;
  if (META_SCENE_RE.test(head) && line.length < 60) return true;
  if (!line && META_SCENE_RE.test([screen, subtitle, title, label].join(' '))) return true;
  return false;
}

function cleanJsonTableFields(text) {
  const arr = jsonItems(parseJsonLoose(text));
  if (!arr) return null;
  const cleaned = arr.map((it) => {
    const o = {};
    Object.keys(it).forEach((k) => {
      const v = it[k];
      o[k] = typeof v === 'string' ? stripMdTables(v) : v;
    });
    return o;
  }).filter((o) => !isMetaSceneItem(o));
  if (!cleaned.length) return null;
  return JSON.stringify(cleaned);
}

function parseIdeaItems(text) {
  const arr = jsonItems(parseJsonLoose(text));
  if (!arr) return null;
  const ok = arr.filter((x) => x && typeof x === 'object' && x.title);
  return ok.length ? ok.slice(0, 6) : null;
}

/* 재호출 뒤에도 겹치면 통과시키지 않고, 아직 쓰지 않은 발상 축으로 강제 교체한다. */
const AXES = [
  { name: '시점 역전', desc: '결과를 만든 사람이 아니라 그 결정을 받아들여야 했던 반대편의 시점에서 다시 본다',
    title: (kw) => '반대편에서 본 ' + kw, logline: (kw) => kw + '를 당연하게 여긴 쪽이 아니라, 그 결정을 견뎌야 했던 쪽에서 다시 본다.',
    hook: (kw) => '반대편에서 보면 이 장면은 완전히 다릅니다.', device: '같은 장면을 두 시점으로 나눠 교차 편집' },
  { name: '제약 실험', desc: '조건 하나를 극단으로 묶고 같은 목표에 다시 도전해 무엇이 무너지는지 본다',
    title: (kw) => kw + ', 조건 하나만 빼고 다시 해봤습니다', logline: (kw) => kw + '에서 조건 하나만 극단으로 묶으면 무엇이 무너지는지 끝까지 본다.',
    hook: (kw) => '딱 하나만 뺐습니다. 그런데 결과가 달라졌습니다.', device: '제약 하나만 남기고 전 과정을 기록' },
  { name: '아카이브 해부', desc: '오래된 기록·영수증·자료를 다시 펼쳐 지금 기준과 대조한다',
    title: (kw) => '3년 전 기록으로 본 ' + kw, logline: (kw) => kw + '에 남아 있던 옛 기록을 지금 기준으로 다시 해부한다.',
    hook: (kw) => '옛날 기록을 다시 펼쳐봤습니다. 숫자가 달랐습니다.', device: '과거 자료와 현재를 같은 프레임에' },
  { name: '현장 대조', desc: '같은 시간대의 두 장소·두 사람을 나란히 놓고 차이만 남긴다',
    title: (kw) => kw + ', 두 곳에서 같은 시간에 해봤습니다', logline: (kw) => kw + '를 서로 다른 두 조건에서 같은 시간에 진행해 차이만 남긴다.',
    hook: (kw) => '같은 시간, 두 곳에서 시작했습니다.', device: '분할 화면으로 동시 진행' },
  { name: '실패 복기', desc: '실패한 시도만 모아 원인을 역추적한다',
    title: (kw) => kw + '에서 실패한 것만 모았습니다', logline: (kw) => kw + '의 실패만 모아 왜 무너졌는지 역추적한다.',
    hook: (kw) => '성공은 빼고, 실패만 남겼습니다.', device: '실패 컷을 시간 역순으로 재배치' }
];

function avoidedAxisNames(recent) {
  const s = new Set();
  (recent || []).forEach((r) => AXES.forEach((ax) => { if (String(r.angle_summary || '').indexOf(ax.name) >= 0) s.add(ax.name); }));
  return s;
}

function pickAxis(usedAxes, blockedAxes) {
  const free = AXES.filter((a) => !usedAxes.has(a.name) && !blockedAxes.has(a.name));
  if (free.length) return free[0];
  const anyFree = AXES.filter((a) => !usedAxes.has(a.name));
  return anyFree[0] || null;
}

function axisRewrite(it, ax) {
  const kw = String(it.kw || '').trim() || '이 주제';
  return Object.assign({}, it, {
    title: ax.title(kw),
    logline: ax.logline(kw),
    format: ax.name + ' — ' + ax.desc,
    device: ax.device,
    hook: ax.hook(kw),
    why: '자동 축 전환 — 최근 출고작과 소재가 겹쳐 ' + ax.name + ' 축으로 교체했습니다.',
    axisShifted: true
  });
}

async function recordAnglesServer(env, genre, items) {
  if (!genre || !items || !items.length) return false;
  if (!(await ensureAnglesTable(env))) return false;
  const now = new Date().toISOString();
  const since = new Date(Date.now() - ANGLES_DAYS * 86400000).toISOString();
  const stmts = [];
  items.slice(0, 3).forEach((it) => {
    const title = String(it.title || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    const keywords = [String(it.kw || '').trim(), String(it.format || '').split(' — ')[0]].filter(Boolean).join(' ').slice(0, 60);
    const summary = [String(it.kw || '').trim(), String(it.format || '').split(' — ')[0], String(it.title || '').slice(0, 26)].filter(Boolean).join(' · ').slice(0, 90);
    if (!title && !summary) return;
    stmts.push(env.DB.prepare('INSERT INTO recent_angles (genre, title, keywords, angle_summary, created_at) VALUES (?, ?, ?, ?, ?)').bind(genre, title, keywords, summary || title, now));
  });
  if (!stmts.length) return false;
  stmts.push(env.DB.prepare('DELETE FROM recent_angles WHERE created_at < ?').bind(since));
  try {
    await env.DB.batch(stmts);
  } catch (_) {
    for (const st of stmts) { try { await st.run(); } catch (e) {} }
  }
  return true;
}

/* 모델·키 폴백 체인 — 성공 시 { text, model, keyIndex } 를 돌려주고, 실패하면 예외 */
async function geminiChain(apiKeys, modelCandidates, opts) {
  const { prompt, systemText, imageParts, temperature } = opts;
  const maxOut = Math.min(8192, Math.max(256, Number(opts.maxOutputTokens) || 2800));
  let lastStatus = 500;
  let lastMsg = 'Gemini 호출 실패';
  let quotaHit = false;
  let keyTried = 0;
  modelLoop:
  for (const model of modelCandidates) {
    for (let ki = 0; ki < apiKeys.length; ki++) {
      const endpoint = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(apiKeys[ki])}`;
      try {
        const send = (useJson) => fetch(endpoint, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            contents: [{ parts: [{ text: prompt }, ...imageParts] }],
            systemInstruction: { role: 'system', parts: [{ text: systemText }] },
            generationConfig: Object.assign(
              { temperature, maxOutputTokens: maxOut },
              useJson ? { responseMimeType: 'application/json' } : {}
            ),
          }),
        });
        keyTried++;
        let res = await send(Boolean(opts.json));
        /* JSON 모드를 모르는 모델이 400을 내면 같은 모델로 기존 방식 1회 재시도 */
        if (!res.ok && res.status === 400 && opts.json) res = await send(false);
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
          const text = (data?.candidates?.[0]?.content?.parts || [])
            .map((p) => p.text || '')
            .join('')
            .trim();
          if (text) return { text, model, keyIndex: ki };
        }
        lastStatus = res.status;
        lastMsg = data?.error?.message || `HTTP ${res.status}`;
        if (res.status === 429 || res.status === 503) { quotaHit = true; continue; }
        if (res.status === 404) continue modelLoop;
        break modelLoop;
      } catch (e) {
        lastStatus = 502;
        lastMsg = e.message || 'network error';
      }
    }
  }
  const err = new Error(lastMsg);
  err.status = lastStatus;
  err.quota = quotaHit;
  err.tried = keyTried;
  throw err;
}

/* 런다운·세계관 같은 마크다운 결과에서 비교할 '각도 표면'(제목·로그라인·도입부)을 뽑는다 */
function proseSurface(text) {
  const t = String(text || '');
  const log = (t.match(/\|[^|\n]*로그라인[^|\n]*\|([^|\n]{2,120})\|/) || [])[1] || '';
  const h = (t.match(/^##\s+([^\n]{2,80})/m) || [])[1] || '';
  /* 로그라인·첫 제목이 있으면 그것만 비교한다(본문 전체를 넣으면 희석되어 겹침을 놓친다) */
  if (log || h) return (String(log).trim() + ' ' + String(h).trim()).trim();
  return t.slice(0, 160).trim();
}

function axisShiftBlock(topic, ax) {
  return [
    '> 🔁 **자동 축 전환** — 최근 14일 출고작과 각도가 겹쳐, 제목·로그라인·콜드 오픈을 아래 축으로 교체했습니다.',
    '> 축: **' + ax.name + '** — ' + ax.desc,
    '',
    '**교체 제목** — ' + ax.title(topic),
    '**교체 로그라인** — ' + ax.logline(topic),
    '**교체 콜드 오픈 0:00–0:03** — ' + ax.hook(topic),
    ''
  ].join('\n');
}

async function handleGenerate(request, env) {
  const apiKeys = geminiKeys(env);
  if (!apiKeys.length) {
    return jsonResponse({ ok: false, code: 'no_server_key', error: '서버에 GEMINI_API_KEY가 없습니다.' }, 501);
  }
  let body;
  try {
    body = await request.json();
  } catch (_) {
    return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400);
  }

  const prompt = stripInternalIds(String(body.prompt || '').trim());
  if (!prompt) return jsonResponse({ ok: false, error: 'prompt가 비어 있습니다.' }, 400);
  if (prompt.length > 30000) return jsonResponse({ ok: false, error: '입력이 너무 깁니다.' }, 400);

  const rawImages = Array.isArray(body.images) ? body.images : (body.image ? [body.image] : []);
  const imageParts = [];
  for (const img of rawImages.slice(0, 2)) {
    let mime = String((img && (img.mimeType || img.mime)) || 'image/jpeg').toLowerCase();
    let data = String((img && (img.data || img.base64)) || '').trim();
    const dm = data.match(/^data:([^;]+);base64,(.*)$/s);
    if (dm) { mime = dm[1].toLowerCase(); data = dm[2]; }
    data = data.replace(/\s+/g, '');
    if (!/^image\/(jpeg|jpg|png|webp|gif)$/.test(mime)) {
      return jsonResponse({ ok: false, error: '이미지는 JPEG·PNG·WEBP만 보낼 수 있습니다.' }, 400);
    }
    if (!data) return jsonResponse({ ok: false, error: '이미지 데이터가 비어 있습니다.' }, 400);
    if (data.length > 5600000) return jsonResponse({ ok: false, error: '이미지가 너무 큽니다. 4MB 이하로 줄여 주세요.' }, 413);
    imageParts.push({ inlineData: { mimeType: mime === 'image/jpg' ? 'image/jpeg' : mime, data } });
  }

  const preferred = String(body.model || '').trim();
  const candidates = MODEL_CHAIN.includes(preferred)
    ? [preferred, ...MODEL_CHAIN.filter((m) => m !== preferred)]
    : MODEL_CHAIN;

  const temperature = typeof body.temperature === 'number'
    ? Math.min(1.2, Math.max(0, body.temperature))
    : 0.72;
  const maxOutputTokens = Math.min(8192, Math.max(256, Number(body.maxOutputTokens) || 2800));

  const reqSystem = stripInternalIds(String(body.system || '').trim());
  let systemText = reqSystem ? (TV_WRITER_SYSTEM + '\n\n[요청별 추가 지침]\n' + reqSystem.slice(0, 8000)) : TV_WRITER_SYSTEM;

  /* v3.4 · 같은 장르로 이미 나간 각도를 읽어 회피 지시를 시스템에 넣는다 */
  const genre = String(body.genre || '').trim().slice(0, 24);
  const topic = stripInternalIds(String(body.topic || '').trim().slice(0, 200));
  let avoided = [];
  if (genre && dbReady(env)) {
    avoided = await recentAngles(env, genre);
    const block = angleAvoidBlock(avoided, genre);
    if (block) systemText = systemText + '\n\n' + block;
  }

  const started = Date.now();
  const budgetMs = Math.min(45000, Math.max(8000, Number(body.budgetMs) || 30000));
  const kind = String(body.kind || '').trim();
  /* #ideas · JSON 전용 응답 모드 (기존 API 호출과 호환: 요청할 때만 붙는다) */
  const wantJson = body.json === true || kind === 'ideas';
  const genOpts = { prompt, systemText, imageParts, temperature, maxOutputTokens, json: wantJson };
  let first;
  try {
    first = await geminiChain(apiKeys, candidates, genOpts);
  } catch (e) {
    const fail = { ok: false, error: e.message || 'Gemini 호출 실패', keys: apiKeys.length, tried: e.tried || 0 };
    if (e.quota) { fail.code = 'quota'; fail.hint = '공용 키 할당량을 모두 썼습니다. 설정에서 내 Gemini 키를 연결하면 바로 이어집니다.'; }
    return jsonResponse(fail, e.status >= 400 ? e.status : 502);
  }

  let text = first.text;
  let modelUsed = first.model;
  const keyIndex = first.keyIndex;
  const dedupe = { threshold: SIM_JACCARD, window: ANGLES_DAYS, kind: kind || 'auto', checked: 0, conflicts: 0, retried: false, replaced: 0, skipped: '' };
  const isIdeas = kind === 'ideas' || (!kind && /^\s*(\[|```json)/.test(text));
  const isProse = kind === 'script' || kind === 'series';

  const retryWith = async (blockList, axisHint) => {
    const elapsed = Date.now() - started;
    const est = Math.max(3500, elapsed);
    if (elapsed + est + 2500 > budgetMs) { dedupe.skipped = 'budget'; return null; }
    const lines = [
      '[자동 중복 차단 — 재생성 1회]',
      '방금 초안이 최근 출고작과 소재·제목이 겹쳤다. 아래 각도는 이번 응답에서 절대 쓰지 마라.',
      blockList.map((a, i2) => (i2 + 1) + '. ' + a).join('\n'),
      '같은 장르·같은 주제라도 ' + axisHint + ' 같은 다른 발상 축으로 새로 써라. 겹친 항목의 제목·소재는 유지하지 마라.',
      '첫머리 문장과 콜드 오픈 구성도 서로 다르게 쓴다.'
    ];
    try {
      const second = await geminiChain(apiKeys, [modelUsed, ...candidates.filter((m) => m !== modelUsed)], Object.assign({}, genOpts, { systemText: systemText + '\n\n' + lines.join('\n') }));
      dedupe.retried = true;
      return second;
    } catch (_) {
      return null;
    }
  };

  if (isIdeas && genre && dbReady(env)) {
    let items = parseIdeaItems(text);
    if (items && items.length) {
      dedupe.checked = items.length;
      let hits = angleConflicts(items, avoided);
      dedupe.conflicts = hits.length;
      if (hits.length) {
        const blockList = hits.map((h) => h.recent.angle_summary || h.recent.title).filter(Boolean).filter((v, i2, arr) => arr.indexOf(v) === i2).slice(0, 8);
        const second = await retryWith(blockList, '시점 역전 · 제약 실험 · 아카이브 해부');
        if (second) {
          const items2 = parseIdeaItems(second.text);
          if (items2 && items2.length) { text = second.text; items = items2; modelUsed = second.model; }
        }
      }

      /* 재생성 뒤에도 겹치는 항목은 통과시키지 않고 미사용 발상 축으로 강제 교체 */
      const again = angleConflicts(items, avoided);
      dedupe.conflicts = again.length;
      if (again.length) {
        const used = new Set(items.map((it) => String(it.format || '').split(' — ')[0]));
        const blocked = avoidedAxisNames(avoided);
        let changed = false;
        items = items.map((it) => {
          if (!angleConflicts([it], avoided).length) return it;
          const ax = pickAxis(used, blocked);
          if (!ax) return it;
          used.add(ax.name);
          changed = true;
          dedupe.replaced++;
          return axisRewrite(it, ax);
        });
        if (changed) text = JSON.stringify(items);
      }

      try { await recordAnglesServer(env, genre, items); } catch (_) {}
    }
  } else if (isProse && genre && dbReady(env)) {
    /* S 런다운 · 04 세계관 — 제목·로그라인·도입부를 기준으로 같은 게이트를 건다 */
    const surface = proseSurface(text);
    const baseItem = { kw: topic, title: surface.slice(0, 120), format: '', logline: surface };
    dedupe.checked = 1;
    let hits = angleConflicts([baseItem], avoided);
    dedupe.conflicts = hits.length;
    if (hits.length) {
      const blockList = hits.map((h) => h.recent.angle_summary || h.recent.title).filter(Boolean).filter((v, i2, arr) => arr.indexOf(v) === i2).slice(0, 8);
      const second = await retryWith(blockList, '시점 역전 · 제약 실험 · 아카이브 해부 · 실패 복기');
      if (second) {
        const s2 = proseSurface(second.text);
        if (s2) {
          text = second.text;
          modelUsed = second.model;
          baseItem.title = s2.slice(0, 120);
          baseItem.logline = s2;
        }
      }
      const again = angleConflicts([baseItem], avoided);
      dedupe.conflicts = again.length;
      if (again.length) {
        const ax = pickAxis(new Set(), avoidedAxisNames(avoided));
        if (ax) {
          text = axisShiftBlock(topic || '이 주제', ax) + '\n' + text;
          dedupe.replaced = 1;
        }
      }
    }
    try { await recordAnglesServer(env, genre, [{ kw: topic, title: baseItem.title, format: '' }]); } catch (_) {}
  }

  /* v4.2.1 · 02 ACT 대본 후처리 — 표·비교 메타가 씬 칸에 남지 않게 */
  if (body.stripTables === true) {
    const cleaned = cleanJsonTableFields(text);
    if (cleaned) text = cleaned;
  }

  return jsonResponse({
    ok: true, text, model: modelUsed, via: 'server', keyIndex,
    keyCount: apiKeys.length, images: imageParts.length,
    genre: genre || '', avoidedAngles: avoided.length, dedupe
  });
}


/* ============================================================
   v4.0 · POST /api/studio/package
   - 01 기획안 + 02 촬영 순서표 + 채널 DNA → 시사회 3종 · 썸네일 3안 ·
     경쟁 피드 2개 · What-If 사유를 JSON 하나로 돌려준다.
   - 사람이 읽는 제목·요약만 받고, 응답은 jsonResponse의 Output Sanitizer를 지난다.
   ============================================================ */
const PACKAGE_SYSTEM = [
  TV_WRITER_SYSTEM,
  '[이 작업의 목적] 업로드 전 점검용 패키지를 만든다. 실제로 생성된 씬 번호와 규칙을 인용하고, 고정 문구를 쓰지 않는다.',
  '[금지] "솔직 리뷰 총정리" 같은 상투적 제목, 존재하지 않는 채널·조회수를 사실처럼 단정하는 표현, 이모지 남발, 과장·홍보 말투.',
  '[형식] 설명 없이 JSON 하나만 출력한다. 모든 문장은 한국어 완성형으로 쓴다.'
].join('\n');

const DIAG_SYSTEM = [
  '너는 한국 유튜브 채널을 10년 넘게 운영해 온 편집장이다.',
  '[역할] 지금 수정 중인 제목·썸네일 카피·첫 3초 훅만 보고 클릭률과 이탈 리스크를 직설적으로 짚는다.',
  '[금지] 칭찬 먼저 하기, 일반론, 과장·홍보 말투. 근거 없는 단정도 쓰지 않는다.',
  '[형식] 설명 없이 JSON 하나만. {"lines":["리스크 1","리스크 2"],"suggestion":"가장 먼저 고칠 한 가지"}'
].join('\n');

function clampText(v, n) {
  return String(v == null ? '' : v).replace(/\s+/g, ' ').trim().slice(0, n);
}
function pkgNum(v, fb) {
  const n = Number(v);
  return Number.isFinite(n) ? n : fb;
}
function parseJsonObject(text) {
  const raw = String(text || '').replace(/```json/gi, '```').replace(/```/g, '').trim();
  const a = raw.indexOf('{');
  const b = raw.lastIndexOf('}');
  if (a < 0 || b <= a) return null;
  try { return JSON.parse(raw.slice(a, b + 1)); } catch (_) { return null; }
}

function buildPackagePrompt(body) {
  const plan = (body && body.plan) || {};
  const cue = (body && body.cue) || {};
  const dna = (body && body.dna) || {};
  const scenes = Array.isArray(cue.scenes) ? cue.scenes.slice(0, 24) : [];
  const lines = scenes.map((s) => 'SCENE ' + clampText(s.no, 4) + ' [' + clampText(s.time, 18) + '] ' + clampText(s.title, 40) +
    ' / 화면: ' + clampText(s.screen, 60) + ' / 자막: ' + clampText(s.subtitle, 50) + ' / 대사: ' + clampText(s.line, 140));
  const thumb = plan.thumb_copy || {};
  return [
    '아래 장편 기획의 업로드 전 패키지를 만든다.',
    '제목: ' + clampText(plan.title, 120),
    '주제: ' + clampText(plan.topic, 120),
    '길이: ' + pkgNum(plan.minutes, 10) + '분 / 톤: ' + clampText(plan.tone, 20),
    plan.genre ? '장르: ' + clampText(plan.genre, 20) : '',
    plan.persona ? '채널 시선: ' + clampText(plan.persona, 80) : '',
    plan.target ? '타겟: ' + clampText(plan.target, 80) : '',
    plan.seed ? '고유 조건: ' + clampText(plan.seed, 160) : '',
    plan.hook ? '첫 3초 훅: ' + clampText(plan.hook, 180) : '',
    (thumb.top_line || thumb.bottom_line) ? '현재 썸네일 카피: ' + clampText(thumb.top_line, 20) + ' / ' + clampText(thumb.bottom_line, 20) : '',
    '채널 DNA: ' + [clampText(dna.channel, 40), clampText(dna.genre, 20), clampText(dna.tone, 20)].filter(Boolean).join(' · '),
    Array.isArray(cue.acts) && cue.acts.length ? '막 구조: ' + cue.acts.map((a) => 'ACT ' + a.n + ' ' + clampText(a.title, 40)).join(' / ') : '',
    '촬영 순서표:',
    ...(lines.length ? lines : ['(씬이 아직 없으면 제목·주제만으로 판단한다)']),
    '',
    '아래 JSON 하나만 출력한다.',
    '{"screening_critiques":[{"scene":4,"at":"SCENE 4 [12:00–15:00]","quote":"그 씬의 규칙·대사 한 구절을 그대로","critique":"허점을 찌르는 악플·혹평 1~2문장","fix":"이 기획에서 바로 고칠 수 있는 처방 1문장","checklist":"체크리스트용 15자 이내 항목"},{"scene":2,"at":"...","quote":"...","critique":"...","fix":"...","checklist":"..."},{"scene":7,"at":"...","quote":"...","critique":"...","fix":"...","checklist":"..."}],"thumbnails":{"A":{"top_line":"8~12자","bottom_line":"8~12자","emphasis_word":"한 단어","visual_direction":"어떤 컷을 쓰면 좋은지 한 줄"},"B":{"top_line":"8~12자","bottom_line":"8~12자","emphasis_word":"한 단어","visual_direction":"한 줄"},"C":{"top_line":"8~12자","bottom_line":"8~12자","emphasis_word":"한 단어","visual_direction":"한 줄"}},"competitor_feed":[{"title":"실제로 검색될 법한 경쟁 영상 제목","channel":"채널명","views":"조회수 18만회 · 2주 전"},{"title":"...","channel":"...","views":"..."}],"what_if_deltas":{"cold":{"ctr":0.4,"ret":8,"reason":"이 기획에 맞는 근거 1줄"},"reset":{"ctr":0,"ret":6,"reason":"..."},"titleDup":{"ctr":0.4,"ret":0,"reason":"..."},"proof":{"ctr":0,"ret":3,"reason":"..."}}}',
    'screening_critiques는 정확히 3개, thumbnails는 A/B/C 3안, competitor_feed는 정확히 2개, what_if_deltas는 cold/reset/titleDup/proof 4개를 모두 넣는다.',
    '썸네일 카피는 어절 단위로 읽히는 완성형 8~12자로 쓴다. 제목과 같은 단어를 그대로 반복하지 않는다.',
    '경쟁 영상 제목에 "솔직 리뷰 총정리" 같은 고정 문구를 쓰지 않는다.'
  ].filter(Boolean).join('\n');
}

function normalizePackage(obj) {
  if (!obj || typeof obj !== 'object') return null;
  const crit = Array.isArray(obj.screening_critiques) ? obj.screening_critiques : null;
  const th = obj.thumbnails && typeof obj.thumbnails === 'object' ? obj.thumbnails : null;
  const comp = Array.isArray(obj.competitor_feed) ? obj.competitor_feed : null;
  if (!crit || !th || !comp) return null;
  const critOut = crit.slice(0, 3).map((c, i) => ({
    scene: Number(c && c.scene) || (i + 1),
    at: clampText(c && c.at, 30),
    quote: clampText(c && (c.quote || c.evidence), 180),
    critique: clampText(c && (c.critique || c.text || c.comment), 320),
    fix: clampText(c && (c.fix || c.prescription || c.solution), 320),
    checklist: clampText(c && (c.checklist || c.check || c.todo), 90),
  })).filter((c) => c.critique);
  if (critOut.length < 3) return null;
  const thumbs = {};
  ['A', 'B', 'C'].forEach((k) => {
    const x = th[k] || th[String(k).toLowerCase()] || {};
    const top = clampText(x.top_line || x.top, 20);
    const bottom = clampText(x.bottom_line || x.bottom, 20);
    thumbs[k] = top && bottom ? {
      top_line: top,
      bottom_line: bottom,
      emphasis_word: clampText(x.emphasis_word || x.emphasis, 12),
      visual_direction: clampText(x.visual_direction || x.direction, 90),
    } : null;
  });
  if (!thumbs.A || !thumbs.B || !thumbs.C) return null;
  const competitors = comp.slice(0, 2).map((c) => ({
    title: clampText(c && c.title, 90),
    channel: clampText(c && (c.channel || c.channel_name), 40),
    views: clampText(c && (c.views || c.view_count || c.meta), 40),
  })).filter((c) => c.title);
  if (competitors.length < 2) return null;
  const w = obj.what_if_deltas && typeof obj.what_if_deltas === 'object' ? obj.what_if_deltas : {};
  const deltas = {};
  [['cold', 'cold'], ['reset', 'reset'], ['titleDup', 'title_dup'], ['proof', 'proof']].forEach((pair) => {
    const r = w[pair[0]] || w[pair[1]] || {};
    deltas[pair[0]] = {
      ctr: pkgNum(r.ctr, 0),
      ret: pkgNum(r.ret != null ? r.ret : r.retention, 0),
      reason: clampText(r.reason || r.why, 140),
    };
  });
  return { screening_critiques: critOut, thumbnails: thumbs, competitor_feed: competitors, what_if_deltas: deltas };
}

async function handleStudioPackage(request, env) {
  const apiKeys = geminiKeys(env);
  if (!apiKeys.length) {
    return jsonResponse({ ok: false, code: 'no_server_key', error: '서버에 GEMINI_API_KEY가 없습니다.' }, 501);
  }
  let body;
  try { body = await request.json(); } catch (_) { return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400); }
  const prompt = stripInternalIds(buildPackagePrompt(body));
  if (!prompt) return jsonResponse({ ok: false, error: '요청이 비어 있습니다.' }, 400);
  if (prompt.length > 29000) return jsonResponse({ ok: false, error: '입력이 너무 깁니다.' }, 400);
  try {
    const first = await geminiChain(apiKeys, MODEL_CHAIN, {
      prompt, systemText: PACKAGE_SYSTEM, imageParts: [], temperature: 0.85, maxOutputTokens: 4096,
    });
    const obj = parseJsonObject(first.text);
    if (!obj) return jsonResponse({ ok: false, code: 'unreadable', error: 'AI 응답을 JSON으로 읽지 못했습니다.' }, 502);
    const pkg = normalizePackage(obj);
    if (!pkg) return jsonResponse({ ok: false, code: 'incomplete', error: 'AI가 필요한 항목을 다 채우지 못했습니다.' }, 502);
    return jsonResponse({ ok: true, source: 'ai', model: first.model, package: pkg });
  } catch (e) {
    const fail = { ok: false, code: e.quota ? 'quota' : 'ai_unavailable', error: e.message || 'Gemini 호출 실패' };
    if (e.quota) fail.hint = '공용 키 할당량을 모두 썼습니다. 잠시 뒤 다시 시도해 주세요.';
    return jsonResponse(fail, e.status >= 400 ? e.status : 502);
  }
}

async function handleStudioDiagnose(request, env) {
  const apiKeys = geminiKeys(env);
  if (!apiKeys.length) {
    return jsonResponse({ ok: false, code: 'no_server_key', error: '서버에 GEMINI_API_KEY가 없습니다.' }, 501);
  }
  let body;
  try { body = await request.json(); } catch (_) { return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400); }
  const t = (body && body.text) || {};
  const prompt = [
    '지금 수정 중인 영상의 제목·썸네일 카피·첫 3초 훅이다. 클릭률과 이탈 리스크를 직설적으로 짚는다.',
    '제목: ' + clampText(t.title, 120),
    '썸네일 상단: ' + clampText(t.top_line, 30),
    '썸네일 하단: ' + clampText(t.bottom_line, 30),
    t.emphasis_word ? '강조어: ' + clampText(t.emphasis_word, 20) : '',
    '첫 3초 훅: ' + clampText(t.hook, 200),
    '길이: ' + pkgNum(t.minutes, 0) + '분 / 장르: ' + clampText(t.genre, 20),
    '',
    'JSON 하나만: {"lines":["클릭률 리스크 1문장","이탈 리스크 1문장"],"suggestion":"가장 먼저 고칠 한 가지"}',
    'lines는 정확히 2개. 추상어 대신 이 제목·카피의 실제 단어를 짚어 쓴다.'
  ].filter(Boolean).join('\n');
  try {
    const first = await geminiChain(apiKeys, MODEL_CHAIN, {
      prompt, systemText: DIAG_SYSTEM, imageParts: [], temperature: 0.6, maxOutputTokens: 1200,
    });
    const obj = parseJsonObject(first.text);
    const lines = obj && Array.isArray(obj.lines) ? obj.lines.map((l) => clampText(l, 180)).filter(Boolean).slice(0, 2) : [];
    if (lines.length < 2) return jsonResponse({ ok: false, code: 'unreadable', error: '진단 결과를 읽지 못했습니다.' }, 502);
    return jsonResponse({ ok: true, source: 'ai', model: first.model, diagnosis: { lines, suggestion: clampText(obj.suggestion, 200) } });
  } catch (e) {
    const fail = { ok: false, code: e.quota ? 'quota' : 'ai_unavailable', error: e.message || 'Gemini 호출 실패' };
    return jsonResponse(fail, e.status >= 400 ? e.status : 502);
  }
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

/* ==================================================================
   v3.2 · 클라우드 작업실 — D1 계정 · 세션 · 동기화
   - 비밀번호: PBKDF2-SHA256 + 사용자별 랜덤 솔트 (평문·복호화 가능 저장 없음)
   - 세션: 32바이트 랜덤 토큰, DB에는 SHA-256 해시만 저장 → 로그아웃으로 즉시 폐기
   - 작업실: 사용자별 1행(JSON). baseUpdatedAt로 다른 기기 덮어쓰기 충돌을 감지
   ================================================================== */
const PBKDF2_ITERATIONS = 100000;
const SESSION_TTL_MS = 30 * 24 * 3600 * 1000;
const SYNC_MAX_CHARS = 700 * 1024;
const USERNAME_RE = /^[\p{L}\p{N}._@-]{3,48}$/u;
const PASSWORD_MIN = 8;

function nowIso() { return new Date().toISOString(); }

function b64u(bytes) {
  const arr = new Uint8Array(bytes);
  let bin = '';
  for (let i = 0; i < arr.length; i++) bin += String.fromCharCode(arr[i]);
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function unb64u(str) {
  let t = String(str || '').replace(/-/g, '+').replace(/_/g, '/');
  while (t.length % 4) t += '=';
  const bin = atob(t);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function sha256Hex(text) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(String(text)));
  return Array.from(new Uint8Array(buf)).map((b) => b.toString(16).padStart(2, '0')).join('');
}

async function pbkdf2Hash(password, saltBytes, iterations) {
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(String(password)), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', salt: saltBytes, iterations: iterations || PBKDF2_ITERATIONS, hash: 'SHA-256' },
    base,
    256
  );
  return b64u(new Uint8Array(bits));
}

function safeEqual(a, b) {
  const x = String(a || '');
  const y = String(b || '');
  if (x.length !== y.length) return false;
  let diff = 0;
  for (let i = 0; i < x.length; i++) diff |= x.charCodeAt(i) ^ y.charCodeAt(i);
  return diff === 0;
}

function randomToken() {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return b64u(bytes);
}

function dbReady(env) { return !!(env && env.DB && typeof env.DB.prepare === 'function'); }

function clientIp(request) {
  return String(request.headers.get('cf-connecting-ip') || request.headers.get('x-forwarded-for') || 'anon').split(',')[0].trim();
}

async function readJsonBody(request) {
  try {
    const body = await request.json();
    return body && typeof body === 'object' ? body : {};
  } catch (_) {
    return null;
  }
}

function authTokenOf(request) {
  const h = request.headers.get('authorization') || '';
  const m = h.match(/^Bearer\s+(.+)$/i);
  if (m && m[1].trim()) return m[1].trim();
  return String(request.headers.get('x-zzirit-token') || '').trim();
}

async function sessionOf(request, env) {
  const token = authTokenOf(request);
  if (!token) return null;
  const tokenHash = await sha256Hex(token);
  const row = await env.DB
    .prepare('SELECT s.token_hash, s.expires_at, u.id AS user_id, u.username, u.created_at FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?')
    .bind(tokenHash)
    .first();
  if (!row) return null;
  if (Date.parse(row.expires_at || 0) < Date.now()) {
    try { await env.DB.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(tokenHash).run(); } catch (_) {}
    return null;
  }
  return { tokenHash, userId: Number(row.user_id), username: row.username };
}

async function issueSession(env, userId) {
  const token = randomToken();
  const tokenHash = await sha256Hex(token);
  const created = nowIso();
  const expires = new Date(Date.now() + SESSION_TTL_MS).toISOString();
  await env.DB
    .prepare('INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen) VALUES (?, ?, ?, ?, ?)')
    .bind(tokenHash, userId, created, expires, created)
    .run();
  return { token, expiresAt: expires };
}

function noDb() {
  return jsonResponse({ ok: false, code: 'db_unavailable', error: '클라우드 저장소가 아직 연결되지 않았습니다. 잠시 뒤 다시 시도해 주세요.' }, 503);
}

function bodyError() {
  return jsonResponse({ ok: false, code: 'bad_json', error: '잘못된 JSON 요청입니다.' }, 400);
}

async function handleRegister(request, env) {
  if (!dbReady(env)) return noDb();
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const username = String(body.username || '').trim().toLowerCase();
  const password = String(body.password || '');
  if (!USERNAME_RE.test(username)) {
    return jsonResponse({ ok: false, code: 'bad_username', error: '아이디는 3~48자, 한글·영문·숫자와 . _ - @ 만 쓸 수 있습니다.' }, 400);
  }
  if (password.length < PASSWORD_MIN) {
    return jsonResponse({ ok: false, code: 'weak_password', error: '비밀번호는 8자 이상으로 정해 주세요.' }, 400);
  }
  if (password.length > 128) {
    return jsonResponse({ ok: false, code: 'long_password', error: '비밀번호는 128자 이하로 정해 주세요.' }, 400);
  }
  const taken = await env.DB.prepare('SELECT id FROM users WHERE username = ?').bind(username).first();
  if (taken) {
    return jsonResponse({ ok: false, code: 'username_taken', error: '이미 쓰고 있는 아이디입니다. 로그인해 주세요.' }, 409);
  }
  const saltBytes = new Uint8Array(16);
  crypto.getRandomValues(saltBytes);
  const salt = b64u(saltBytes);
  const hash = await pbkdf2Hash(password, saltBytes, PBKDF2_ITERATIONS);
  const ts = nowIso();
  const ins = await env.DB
    .prepare('INSERT INTO users (username, password_hash, salt, iterations, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)')
    .bind(username, hash, salt, PBKDF2_ITERATIONS, ts, ts)
    .run();
  let userId = Number((ins && ins.meta && ins.meta.last_row_id) || 0);
  if (!userId) {
    const row = await env.DB.prepare('SELECT id FROM users WHERE username = ?').bind(username).first();
    userId = Number((row && row.id) || 0);
  }
  if (!userId) return jsonResponse({ ok: false, error: '계정을 만들지 못했습니다. 잠시 뒤 다시 시도해 주세요.' }, 500);
  const session = await issueSession(env, userId);
  return jsonResponse({ ok: true, token: session.token, expiresAt: session.expiresAt, username, userId, created: true });
}

async function handleLogin(request, env) {
  if (!dbReady(env)) return noDb();
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const username = String(body.username || '').trim().toLowerCase();
  const password = String(body.password || '');
  if (!username || !password) {
    return jsonResponse({ ok: false, code: 'missing', error: '아이디와 비밀번호를 모두 넣어 주세요.' }, 400);
  }
  const ip = clientIp(request);
  const guard = await loginGuardState(env, ip, username);
  if (guard.locked) {
    const mins = Math.max(1, Math.ceil(guard.retryAfter / 60));
    const res = jsonResponse({
      ok: false,
      code: 'locked',
      error: '비밀번호를 여러 번 틀렸습니다. ' + mins + '분 뒤에 다시 시도해 주세요.',
      retryAfter: guard.retryAfter,
    }, 429);
    res.headers.set('retry-after', String(guard.retryAfter));
    return res;
  }
  const row = await env.DB
    .prepare('SELECT id, username, password_hash, salt, iterations, created_at FROM users WHERE username = ?')
    .bind(username)
    .first();
  const failMsg = '아이디 또는 비밀번호가 맞지 않습니다.';
  if (!row) {
    /* 계정이 없어도 같은 시간을 들여 응답해 아이디 존재 여부를 흘리지 않는다 */
    await pbkdf2Hash(password, new Uint8Array(16), PBKDF2_ITERATIONS);
    await loginGuardFail(env, ip, username);
    return jsonResponse({ ok: false, code: 'bad_credentials', error: failMsg }, 401);
  }
  const iterations = Number(row.iterations) || PBKDF2_ITERATIONS;
  const hash = await pbkdf2Hash(password, unb64u(row.salt), iterations);
  if (!safeEqual(hash, row.password_hash)) {
    await loginGuardFail(env, ip, username);
    return jsonResponse({ ok: false, code: 'bad_credentials', error: failMsg }, 401);
  }
  await loginGuardClear(env, ip, username);
  const session = await issueSession(env, Number(row.id));
  return jsonResponse({ ok: true, token: session.token, expiresAt: session.expiresAt, username: row.username, userId: Number(row.id) });
}

async function handleLogout(request, env) {
  if (!dbReady(env)) return noDb();
  const token = authTokenOf(request);
  if (!token) return jsonResponse({ ok: true, loggedOut: false });
  const tokenHash = await sha256Hex(token);
  try { await env.DB.prepare('DELETE FROM sessions WHERE token_hash = ?').bind(tokenHash).run(); } catch (_) {}
  return jsonResponse({ ok: true, loggedOut: true });
}

async function handleMe(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const row = await env.DB.prepare('SELECT updated_at, size FROM workrooms WHERE user_id = ?').bind(s.userId).first();
  return jsonResponse({
    ok: true,
    username: s.username,
    userId: s.userId,
    updatedAt: row ? row.updated_at : '',
    size: row ? Number(row.size || 0) : 0,
  });
}

function parseStored(raw) {
  try { return JSON.parse(raw); } catch (_) { return null; }
}

async function handlePull(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const row = await env.DB.prepare('SELECT payload, updated_at, size FROM workrooms WHERE user_id = ?').bind(s.userId).first();
  if (!row) return jsonResponse({ ok: true, username: s.username, updatedAt: '', payload: null });
  return jsonResponse({
    ok: true,
    username: s.username,
    updatedAt: row.updated_at,
    size: Number(row.size || 0),
    payload: parseStored(row.payload),
  });
}

async function handlePush(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const payload = body.payload;
  if (!payload || typeof payload !== 'object') {
    return jsonResponse({ ok: false, code: 'empty_payload', error: '저장할 작업실 내용이 비어 있습니다.' }, 400);
  }
  let raw;
  try { raw = JSON.stringify(payload); } catch (_) { return bodyError(); }
  if (raw.length > SYNC_MAX_CHARS) {
    return jsonResponse({ ok: false, code: 'too_large', error: '작업실 내용이 너무 큽니다(700KB). 최근 작업·프로젝트 수를 줄여 주세요.' }, 413);
  }
  const base = String(body.baseUpdatedAt || '');
  const row = await env.DB.prepare('SELECT updated_at, payload FROM workrooms WHERE user_id = ?').bind(s.userId).first();
  if (row && base && row.updated_at !== base) {
    return jsonResponse({
      ok: false,
      code: 'conflict',
      error: '다른 기기에서 먼저 저장했습니다. 최신 내용과 합친 뒤 다시 저장합니다.',
      updatedAt: row.updated_at,
      payload: parseStored(row.payload),
    }, 409);
  }
  const now = nowIso();
  await env.DB
    .prepare('INSERT INTO workrooms (user_id, payload, updated_at, size) VALUES (?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at, size = excluded.size')
    .bind(s.userId, raw, now, raw.length)
    .run();
  await env.DB.prepare('UPDATE users SET updated_at = ? WHERE id = ?').bind(now, s.userId).run();
  return jsonResponse({ ok: true, username: s.username, updatedAt: now, size: raw.length });
}

/* ------------------------------------------------------------------
   v3.3 · 계정 관리 — 비밀번호 변경 · 1회성 복구 코드 · 재설정 · 탈퇴
   - 복구 코드는 별도 테이블(recovery_codes)에 SHA-256 해시만 저장한다.
     users 테이블을 건드리지 않으므로 기존 D1에도 무중단으로 붙는다.
   ------------------------------------------------------------------ */
let RECOVERY_TABLE_READY = false;

async function ensureRecoveryTable(env) {
  if (!dbReady(env)) return false;
  if (RECOVERY_TABLE_READY) return true;
  try {
    await env.DB.prepare('CREATE TABLE IF NOT EXISTS recovery_codes (user_id INTEGER PRIMARY KEY, code_hash TEXT NOT NULL, created_at TEXT NOT NULL, used_at TEXT)').run();
    RECOVERY_TABLE_READY = true;
    return true;
  } catch (_) {
    return false;
  }
}

/* ------------------------------------------------------------------
   v3.4 · 익명 최근 출고 각도 (recent_angles)
   - 유저 간 아이디어·대사·구성 중복을 막기 위해, 최근 7일간 이 장르로
     나간 아이디어의 '각도 요약'만 개인정보 없이 저장한다.
   - /api/generate 가 이 목록을 읽어 프롬프트에 회피 지시로 넣고,
     /api/angles 가 새 각도를 기록하며 7일 지난 행을 함께 정리한다.
   ------------------------------------------------------------------ */
const ANGLES_DAYS = 14;
const ANGLES_LIMIT = 18;
const SIM_JACCARD = 0.35; /* 제목·키워드 토큰 Jaccard 기준치 */
let ANGLES_TABLE_READY = false;

async function ensureAnglesTable(env) {
  if (!dbReady(env)) return false;
  if (ANGLES_TABLE_READY) return true;
  try {
    await env.DB.prepare('CREATE TABLE IF NOT EXISTS recent_angles (id INTEGER PRIMARY KEY AUTOINCREMENT, genre TEXT NOT NULL, title TEXT, keywords TEXT, angle_summary TEXT NOT NULL, created_at TEXT NOT NULL)').run();
    /* 이전 스키마(3열)로 만들어진 DB도 무중단으로 확장한다. 이미 있으면 오류를 무시한다. */
    try { await env.DB.prepare('ALTER TABLE recent_angles ADD COLUMN title TEXT').run(); } catch (_) {}
    try { await env.DB.prepare('ALTER TABLE recent_angles ADD COLUMN keywords TEXT').run(); } catch (_) {}
    ANGLES_TABLE_READY = true;
    return true;
  } catch (_) {
    return false;
  }
}

async function recentAngles(env, genre) {
  const g = String(genre || '').trim().slice(0, 24);
  if (!g) return [];
  if (!(await ensureAnglesTable(env))) return [];
  const since = new Date(Date.now() - ANGLES_DAYS * 86400000).toISOString();
  try {
    const rows = await env.DB.prepare('SELECT title, keywords, angle_summary FROM recent_angles WHERE genre = ? AND created_at > ? ORDER BY created_at DESC LIMIT ' + ANGLES_LIMIT).bind(g, since).all();
    return ((rows && rows.results) || []).map((r) => ({ title: String(r.title || '').trim(), keywords: String(r.keywords || '').trim(), angle_summary: String(r.angle_summary || '').trim() })).filter((r) => r.angle_summary || r.title).slice(0, ANGLES_LIMIT);
  } catch (_) {
    return [];
  }
}

function angleAvoidBlock(list, genre) {
  if (!list || !list.length) return '';
  return [
    '[다른 창작자에게 이미 나간 각도 — 절대 반복 금지 · 장르: ' + genre + ']',
    list.slice(0, ANGLES_LIMIT).map((a, i) => (i + 1) + '. ' + (typeof a === 'string' ? a : (a.angle_summary || a.title || ''))).join('\n'),
    '위 각도·제목 패턴·소재와 겹치면 안 된다. 같은 장르에서 이미 나간 접근은 버리고, 완전히 다른 시각·검증 방법·촬영 조건으로 설계하라.',
    '“버린 뻔한 기획” 표에 위 목록 중 최소 1개를 “다른 창작자에게 이미 나간 각도”라는 이유로 넣어라.'
  ].join('\n');
}

async function handleAngles(request, env) {
  if (request.method === 'GET') {
    let genre = '';
    try { genre = new URL(request.url).searchParams.get('genre') || ''; } catch (_) {}
    const list = await recentAngles(env, genre);
    return jsonResponse({ ok: true, genre: String(genre || '').slice(0, 24), window: ANGLES_DAYS, count: list.length, angles: list }, 200, { 'cache-control': 'no-store' });
  }
  let body;
  try { body = await request.json(); } catch (_) { return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400); }
  const genre = String(body.genre || '').trim().slice(0, 24);
  const list = Array.isArray(body.angles) ? body.angles : [];
  if (!genre || !list.length) return jsonResponse({ ok: false, error: 'genre와 angles가 필요합니다.' }, 400);
  if (!(await ensureAnglesTable(env))) return jsonResponse({ ok: false, code: 'no_db', error: 'DB가 연결되지 않았습니다.' }, 503);
  const now = new Date().toISOString();
  const since = new Date(Date.now() - ANGLES_DAYS * 86400000).toISOString();
  const stmts = [];
  list.slice(0, 6).forEach((a) => {
    const obj = (a && typeof a === 'object') ? a : { summary: a };
    const raw = obj.summary || obj.angle_summary || obj.title || '';
    const summary = String(raw).replace(/\s+/g, ' ').trim().slice(0, 80);
    const title = String(obj.title || '').replace(/\s+/g, ' ').trim().slice(0, 80);
    const keywords = String(obj.keywords || obj.kw || '').replace(/\s+/g, ' ').trim().slice(0, 60);
    if (summary || title) stmts.push(env.DB.prepare('INSERT INTO recent_angles (genre, title, keywords, angle_summary, created_at) VALUES (?, ?, ?, ?, ?)').bind(genre, title, keywords, summary || title, now));
  });
  if (!stmts.length) return jsonResponse({ ok: false, error: '기록할 각도가 없습니다.' }, 400);
  stmts.push(env.DB.prepare('DELETE FROM recent_angles WHERE created_at < ?').bind(since));
  try {
    await env.DB.batch(stmts);
  } catch (_) {
    try { for (const st of stmts) await st.run(); } catch (e) { return jsonResponse({ ok: false, error: '저장에 실패했습니다.' }, 500); }
  }
  return jsonResponse({ ok: true, genre, saved: stmts.length - 1, window: ANGLES_DAYS, prunedBefore: since });
}

async function verifyPassword(row, password) {
  const iterations = Number(row && row.iterations) || PBKDF2_ITERATIONS;
  const hash = await pbkdf2Hash(password, unb64u(row && row.salt), iterations);
  return safeEqual(hash, row && row.password_hash);
}

async function setPassword(env, userId, password) {
  const saltBytes = new Uint8Array(16);
  crypto.getRandomValues(saltBytes);
  const salt = b64u(saltBytes);
  const hash = await pbkdf2Hash(password, saltBytes, PBKDF2_ITERATIONS);
  await env.DB
    .prepare('UPDATE users SET password_hash = ?, salt = ?, iterations = ?, updated_at = ? WHERE id = ?')
    .bind(hash, salt, PBKDF2_ITERATIONS, nowIso(), userId)
    .run();
}

const RECOVERY_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';

function newRecoveryCode() {
  const bytes = new Uint8Array(12);
  crypto.getRandomValues(bytes);
  let out = '';
  for (let i = 0; i < bytes.length; i++) out += RECOVERY_ALPHABET[bytes[i] % RECOVERY_ALPHABET.length];
  return 'ZZR-' + out.slice(0, 4) + '-' + out.slice(4, 8) + '-' + out.slice(8, 12);
}

function normRecovery(code) {
  return String(code || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
}

async function recoveryHash(userId, code) {
  return sha256Hex('recovery:' + Number(userId) + ':' + normRecovery(code));
}

function passwordProblem(password) {
  if (String(password || '').length < PASSWORD_MIN) return '비밀번호는 8자 이상으로 정해 주세요.';
  if (String(password || '').length > 128) return '비밀번호는 128자 이하로 정해 주세요.';
  return '';
}

async function handleChangePassword(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const current = String(body.currentPassword || '');
  const next = String(body.newPassword || '');
  const bad = passwordProblem(next);
  if (bad) return jsonResponse({ ok: false, code: 'weak_password', error: bad }, 400);
  const row = await env.DB.prepare('SELECT id, password_hash, salt, iterations FROM users WHERE id = ?').bind(s.userId).first();
  if (!row) return jsonResponse({ ok: false, code: 'unauthorized', error: '계정을 찾지 못했습니다.' }, 401);
  if (!(await verifyPassword(row, current))) {
    return jsonResponse({ ok: false, code: 'bad_credentials', error: '현재 비밀번호가 맞지 않습니다.' }, 401);
  }
  if (current === next) {
    return jsonResponse({ ok: false, code: 'same_password', error: '지금 쓰는 비밀번호와 다르게 정해 주세요.' }, 400);
  }
  await setPassword(env, s.userId, next);
  /* 이 기기 세션은 유지하고, 다른 기기 세션은 폐기한다 */
  try {
    await env.DB.prepare('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?').bind(s.userId, s.tokenHash).run();
  } catch (_) {}
  return jsonResponse({ ok: true, changed: true, otherSessionsDropped: true });
}

async function handleRecoveryCode(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const row = await env.DB.prepare('SELECT id, password_hash, salt, iterations FROM users WHERE id = ?').bind(s.userId).first();
  if (!row) return jsonResponse({ ok: false, code: 'unauthorized', error: '계정을 찾지 못했습니다.' }, 401);
  /* 복구 코드 재발급은 비밀번호로 한 번 더 확인한다(로그인된 기기를 잠깐 빌린 경우 대비) */
  if (!(await verifyPassword(row, String(body.password || '')))) {
    return jsonResponse({ ok: false, code: 'bad_credentials', error: '비밀번호를 다시 확인해 주세요.' }, 401);
  }
  if (!(await ensureRecoveryTable(env))) {
    return jsonResponse({ ok: false, code: 'db_migration', error: '복구 코드 저장소를 준비하지 못했습니다. 잠시 뒤 다시 시도해 주세요.' }, 503);
  }
  const code = newRecoveryCode();
  const hash = await recoveryHash(s.userId, code);
  const ts = nowIso();
  await env.DB
    .prepare('INSERT INTO recovery_codes (user_id, code_hash, created_at, used_at) VALUES (?, ?, ?, NULL) ON CONFLICT(user_id) DO UPDATE SET code_hash = excluded.code_hash, created_at = excluded.created_at, used_at = NULL')
    .bind(s.userId, hash, ts)
    .run();
  /* 원문은 이 응답에서 한 번만 돌려준다. 서버에는 해시만 남는다. */
  return jsonResponse({ ok: true, recoveryCode: code, createdAt: ts, once: true });
}

async function handleResetPassword(request, env) {
  if (!dbReady(env)) return noDb();
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const username = String(body.username || '').trim().toLowerCase();
  const code = String(body.recoveryCode || '');
  const next = String(body.newPassword || '');
  if (!username || !code) return jsonResponse({ ok: false, code: 'missing', error: '아이디와 복구 코드를 모두 넣어 주세요.' }, 400);
  const bad = passwordProblem(next);
  if (bad) return jsonResponse({ ok: false, code: 'weak_password', error: bad }, 400);
  const failMsg = '아이디 또는 복구 코드가 맞지 않습니다.';
  const row = await env.DB.prepare('SELECT id, username FROM users WHERE username = ?').bind(username).first();
  if (!(await ensureRecoveryTable(env))) {
    return jsonResponse({ ok: false, code: 'db_migration', error: '복구 코드를 확인할 수 없습니다. 잠시 뒤 다시 시도해 주세요.' }, 503);
  }
  if (!row) {
    await sha256Hex('recovery:none:' + normRecovery(code));
    return jsonResponse({ ok: false, code: 'bad_recovery', error: failMsg }, 401);
  }
  const rc = await env.DB.prepare('SELECT code_hash, used_at FROM recovery_codes WHERE user_id = ?').bind(row.id).first();
  if (!rc || rc.used_at) {
    /* 이미 쓴 코드·발급한 적 없는 계정 — 같은 문구로 응답해 상태를 흘리지 않는다 */
    await sha256Hex('recovery:used:' + normRecovery(code));
    return jsonResponse({ ok: false, code: 'bad_recovery', error: failMsg + ' (이미 사용한 코드는 다시 쓸 수 없습니다.)' }, 401);
  }
  if (!safeEqual(await recoveryHash(row.id, code), rc.code_hash)) {
    return jsonResponse({ ok: false, code: 'bad_recovery', error: failMsg }, 401);
  }
  await setPassword(env, Number(row.id), next);
  /* 기존 세션 전체 폐기 + 복구 코드 1회 사용 처리 */
  try { await env.DB.prepare('DELETE FROM sessions WHERE user_id = ?').bind(row.id).run(); } catch (_) {}
  try {
    await env.DB.prepare('UPDATE recovery_codes SET used_at = ? WHERE user_id = ?').bind(nowIso(), row.id).run();
  } catch (_) {}
  return jsonResponse({ ok: true, reset: true, username: row.username, sessionsDropped: true, codeUsed: true });
}

async function handleDeleteAccount(request, env) {
  if (!dbReady(env)) return noDb();
  const s = await sessionOf(request, env);
  if (!s) return jsonResponse({ ok: false, code: 'unauthorized', error: '로그인이 필요합니다.' }, 401);
  const body = await readJsonBody(request);
  if (!body) return bodyError();
  const row = await env.DB.prepare('SELECT id, password_hash, salt, iterations FROM users WHERE id = ?').bind(s.userId).first();
  if (!row) return jsonResponse({ ok: false, code: 'unauthorized', error: '계정을 찾지 못했습니다.' }, 401);
  if (!(await verifyPassword(row, String(body.password || '')))) {
    return jsonResponse({ ok: false, code: 'bad_credentials', error: '비밀번호가 맞지 않아 삭제하지 않았습니다.' }, 401);
  }
  const uid = Number(s.userId);
  let recoveryDropped = false;
  if (await ensureRecoveryTable(env)) {
    try { await env.DB.prepare('DELETE FROM recovery_codes WHERE user_id = ?').bind(uid).run(); recoveryDropped = true; } catch (_) {}
  }
  try {
    await env.DB.batch([
      env.DB.prepare('DELETE FROM sessions WHERE user_id = ?').bind(uid),
      env.DB.prepare('DELETE FROM workrooms WHERE user_id = ?').bind(uid),
      env.DB.prepare('DELETE FROM users WHERE id = ?').bind(uid),
    ]);
  } catch (e) {
    /* batch 미지원·부분 실패 시 순차 삭제 */
    try { await env.DB.prepare('DELETE FROM sessions WHERE user_id = ?').bind(uid).run(); } catch (_) {}
    try { await env.DB.prepare('DELETE FROM workrooms WHERE user_id = ?').bind(uid).run(); } catch (_) {}
    try { await env.DB.prepare('DELETE FROM users WHERE id = ?').bind(uid).run(); } catch (_) {}
  }
  const left = await env.DB.prepare('SELECT id FROM users WHERE id = ?').bind(uid).first().catch(() => null);
  if (left) return jsonResponse({ ok: false, code: 'delete_failed', error: '계정을 지우지 못했습니다. 잠시 뒤 다시 시도해 주세요.' }, 500);
  return jsonResponse({ ok: true, deleted: true, username: s.username, recoveryDropped });
}

async function handleAuth(request, env, path) {
  if (path === '/api/auth/register') return handleRegister(request, env);
  if (path === '/api/auth/login') return handleLogin(request, env);
  if (path === '/api/auth/logout') return handleLogout(request, env);
  if (path === '/api/auth/me') return handleMe(request, env);
  if (path === '/api/auth/change-password') return handleChangePassword(request, env);
  if (path === '/api/auth/recovery-code') return handleRecoveryCode(request, env);
  if (path === '/api/auth/reset-password') return handleResetPassword(request, env);
  if (path === '/api/auth/delete') return handleDeleteAccount(request, env);
  return jsonResponse({ ok: false, error: 'Not Found' }, 404);
}

async function dbStatus(env) {
  if (!dbReady(env)) return false;
  try {
    const row = await env.DB.prepare('SELECT 1 AS ok').first();
    return !!(row && Number(row.ok) === 1);
  } catch (_) {
    return false;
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

/* ------------------------------------------------------------------
   v4.4 · 공개 페이지 폴백 — YouTube Data API 키가 막히거나(401/403)
   하루 할당량이 끝나도(429) 05 채널 연결·07 블루오션이 멈추지 않게 한다.
   키 없이 youtube.com 공개 페이지·공개 검색이 돌려주는 실제 값만 쓴다.
   ------------------------------------------------------------------ */
function ytParseCount(text) {
  const s = String(text || '').replace(/,/g, '');
  const eok = s.match(/([\d.]+)\s*억/);
  if (eok) return Math.round(parseFloat(eok[1]) * 1e8);
  const man = s.match(/([\d.]+)\s*만/);
  if (man) return Math.round(parseFloat(man[1]) * 1e4);
  const cheon = s.match(/([\d.]+)\s*천/);
  if (cheon) return Math.round(parseFloat(cheon[1]) * 1e3);
  const en = s.match(/([\d.]+)\s*([KMB])\b/i);
  if (en) {
    const n = parseFloat(en[1]);
    const u = en[2].toUpperCase();
    return Math.round(n * (u === 'B' ? 1e9 : u === 'M' ? 1e6 : 1e3));
  }
  const num = s.replace(/[^\d]/g, '');
  return num ? parseInt(num, 10) : 0;
}

function ytClockToSec(text) {
  const parts = String(text || '').trim().split(':').map((x) => parseInt(x, 10));
  if (parts.length < 2 || parts.some((n) => isNaN(n))) return 0;
  return parts.reduce((a, b) => a * 60 + b, 0);
}

function ytDeep(obj, key, out) {
  const bag = out || [];
  if (!obj || typeof obj !== 'object') return bag;
  if (Array.isArray(obj)) {
    obj.forEach((x) => ytDeep(x, key, bag));
    return bag;
  }
  if (obj[key]) bag.push(obj[key]);
  Object.keys(obj).forEach((k) => {
    if (k === key) return;
    const v = obj[k];
    if (v && typeof v === 'object') ytDeep(v, key, bag);
  });
  return bag;
}

function ytInitialDataFromHtml(html) {
  const m = String(html || '').match(/var ytInitialData\s*=\s*(\{[\s\S]*?\});<\/script>/);
  if (!m) return null;
  try { return JSON.parse(m[1]); } catch (_) { return null; }
}

async function ytPublicHtml(path) {
  try {
    const res = await fetch('https://www.youtube.com' + path, {
      headers: { 'user-agent': UA, 'accept-language': 'ko-KR,ko;q=0.9,en;q=0.8' },
      cf: { cacheTtl: 900 },
    });
    if (!res.ok) return { ok: false, status: res.status, html: '' };
    return { ok: true, status: res.status, html: await res.text() };
  } catch (e) {
    return { ok: false, status: 0, html: '', reason: e.message || 'network error' };
  }
}

function ytLockupVideo(lk) {
  if (!lk || !lk.contentId) return null;
  const meta = ((lk.metadata || {}).lockupMetadataViewModel) || {};
  const title = String(((meta.title || {}).content) || '').trim();
  const rows = (((meta.metadata || {}).contentMetadataViewModel || {}).metadataRows) || [];
  let views = 0;
  let published = '';
  rows.forEach((r) => ((r || {}).metadataParts || []).forEach((p, i) => {
    const txt = String((((p || {}).text || {}).content) || ((p || {}).accessibilityLabel) || '');
    if (!txt) return;
    if (/조회수|views?/i.test(txt) || (p.leadingIcon && p.leadingIcon.name === 'PLAY_ARROW_OUTLINED')) views = ytParseCount(txt);
    else if (i > 0) published = published || txt;
  }));
  let duration = '';
  ytDeep(lk, 'thumbnailBadgeViewModel', []).forEach((b) => {
    const t = String(b.text || '');
    if (!duration && /^\d+:\d{2}/.test(t)) duration = t;
  });
  const thumb = (ytDeep(lk, 'thumbnailViewModel', [])[0] || {});
  return {
    videoId: lk.contentId,
    url: 'https://www.youtube.com/watch?v=' + lk.contentId,
    title: cleanText(title, 140),
    publishedAt: '',
    publishedText: cleanText(published, 20),
    duration: ytClockToSec(duration),
    durationLabel: duration,
    views,
    thumb: 'https://i.ytimg.com/vi/' + lk.contentId + '/mqdefault.jpg',
    thumbHq: 'https://i.ytimg.com/vi/' + lk.contentId + '/hqdefault.jpg',
    likes: 0,
    comments: 0,
  };
}

function ytPublicChannelPath(spec, input) {
  if (spec && spec.id) return '/channel/' + spec.id;
  if (spec && spec.handle) return '/@' + String(spec.handle).replace(/^@/, '');
  const raw = String(input || '').trim();
  const h = raw.match(/@([A-Za-z0-9._-]{2,})/);
  if (h) return '/@' + h[1];
  const id = raw.match(/(UC[A-Za-z0-9_-]{20,})/);
  if (id) return '/channel/' + id[1];
  return '';
}

async function ytPublicFindChannelId(q) {
  const r = await ytPublicHtml('/results?search_query=' + encodeURIComponent(q) + '&sp=EgIQAg%253D%253D&hl=ko');
  if (!r.ok) return '';
  const m = String(r.html).match(/"channelId":"(UC[A-Za-z0-9_-]{20,})"/);
  return m ? m[1] : '';
}

async function publicChannelFallback(spec, input, max) {
  let path = ytPublicChannelPath(spec, input);
  if (!path) {
    const cid = await ytPublicFindChannelId((spec && spec.query) || input);
    if (!cid) return null;
    path = '/channel/' + cid;
  }
  let page = await ytPublicHtml(path);
  if (!page.ok) return null;
  let data = ytInitialDataFromHtml(page.html);
  if (!data) return null;
  let lockups = ytDeep(data, 'lockupViewModel', []);
  if (!lockups.length) {
    const vids = await ytPublicHtml(path + '/videos');
    if (vids.ok) {
      const d2 = ytInitialDataFromHtml(vids.html);
      if (d2) { data = d2; lockups = ytDeep(d2, 'lockupViewModel', []); }
    }
  }
  if (!lockups.length) return null;

  const cm = ((data.metadata || {}).channelMetadataRenderer) || {};
  const header = ((((data.header || {}).pageHeaderRenderer || {}).content) || {}).pageHeaderViewModel || {};
  const hRows = ((((header.metadata || {}).contentMetadataViewModel) || {}).metadataRows) || [];
  const parts = [];
  hRows.forEach((r) => ((r || {}).metadataParts || []).forEach((p) => {
    const txt = String((((p || {}).text || {}).content) || '');
    if (txt) parts.push(txt);
  }));
  let handle = '';
  let subs = null;
  let videoCount = 0;
  parts.forEach((t) => {
    if (/^@/.test(t)) handle = t;
    if (/구독자|subscribers?/i.test(t)) subs = ytParseCount(t);
    if (/동영상|videos?/i.test(t)) videoCount = ytParseCount(t.replace(/동영상|videos?/gi, ''));
  });
  const avatars = ytDeep(header, 'avatarViewModel', []);
  const avSrc = ((((avatars[0] || {}).image) || {}).sources) || [];
  const cmAvatar = (((cm.avatar || {}).thumbnails) || [])[0] || {};

  const videos = lockups.map(ytLockupVideo).filter(Boolean).slice(0, max);
  if (!videos.length) return null;
  const views = videos.map((v) => v.views);
  const sorted = views.slice().sort((a, b) => a - b);
  const total = videos.reduce((a, v) => a + v.views, 0);

  return {
    ok: true,
    source: 'youtube-public-page',
    handled: spec && spec.handle ? 'handle' : (spec && spec.id ? 'id' : 'search'),
    channel: {
      id: cm.externalId || (spec && spec.id) || '',
      title: cleanText(cm.title || '', 80),
      handle: handle || ((spec && spec.handle) || ''),
      description: cleanText(cm.description || '', 500),
      publishedAt: '',
      country: '',
      thumbnail: avSrc[0] ? (avSrc[0].url || '') : (cmAvatar.url || ''),
      subscribers: subs,
      views: 0,
      videoCount,
      keywords: '',
    },
    videos,
    stats: {
      sampleSize: videos.length,
      avgViews: Math.round(total / videos.length),
      medianViews: sorted.length ? (sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : Math.round((sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2)) : 0,
      maxViews: Math.max.apply(null, views),
      minViews: Math.min.apply(null, views),
      likeRate: 0,
      commentRate: 0,
      avgDuration: Math.round(videos.reduce((a, v) => a + v.duration, 0) / videos.length),
      source: 'youtube-public-page',
      fetchedAt: new Date().toISOString(),
    },
  };
}

/* 07 블루오션 — 공식 인기 차트가 막혔을 때 공개 검색으로 실제 영상을 모은다.
   공식 차트가 아니므로 degraded=true 로 표시하고 화면에서도 그 사실을 적는다. */
const TREND_FB_TTL = 900;
const TREND_FB_MEM = new Map();
const TREND_FB_QUERIES = {
  KR: ['요즘 인기', '화제'],
  JP: ['人気 動画', '話題'],
  US: ['trending videos', 'viral'],
  GB: ['trending videos', 'viral'],
  TW: ['熱門 影片', '話題'],
  HK: ['熱門 影片', '話題'],
  DE: ['trending videos', 'viral'],
  FR: ['tendances vidéos', 'viral'],
  IN: ['trending videos', 'viral'],
};
function trendFallbackQueries(region) {
  return TREND_FB_QUERIES[region] || ['trending videos', 'viral'];
}
async function publicTrendsFallback(regions, max) {
  const key = regions.join(',') + '|' + max;
  const hit = TREND_FB_MEM.get(key);
  if (hit && Date.now() - hit.at < TREND_FB_TTL * 1000) return hit.body;
  const out = {};
  const errors = [];
  for (const region of regions) {
    const seen = {};
    const items = [];
    const hl = region === 'KR' ? 'ko' : region === 'JP' ? 'ja' : 'en';
    for (const q of trendFallbackQueries(region)) {
      const r = await innertubeSearch(q, { gl: region, hl });
      (r.items || []).forEach((it) => {
        if (!it.videoId || seen[it.videoId]) return;
        seen[it.videoId] = 1;
        items.push({
          region,
          videoId: it.videoId,
          url: it.url,
          title: it.title,
          channelTitle: it.channelTitle,
          categoryId: '',
          category: '공개 검색 · 인기',
          publishedAt: '',
          publishedText: it.publishedText || '',
          views: it.views || 0,
          likes: 0,
          comments: 0,
          tags: [],
          description: '',
          thumb: it.thumb,
          thumbHq: it.thumbHq,
          duration: it.duration || '',
        });
      });
      if (!r.items || !r.items.length) errors.push({ region, status: 502, message: r.reason || '공개 검색 실패' });
    }
    items.sort((a, b) => (b.views || 0) - (a.views || 0));
    out[region] = { region, ok: items.length > 0, items: items.slice(0, max), categories: [{ id: 'public', name: '공개 검색 · 인기' }] };
  }
  const total = Object.keys(out).reduce((a, k) => a + out[k].items.length, 0);
  const body = {
    ok: total > 0,
    source: 'youtube-public-search',
    degraded: true,
    note: '공식 인기 차트 대신 유튜브 공개 검색으로 모은 실제 영상입니다.',
    fetchedAt: new Date().toISOString(),
    regions: out,
    total,
    discontinuities: errors,
  };
  if (total) {
    TREND_FB_MEM.set(key, { at: Date.now(), body });
    if (TREND_FB_MEM.size > 12) TREND_FB_MEM.delete(TREND_FB_MEM.keys().next().value);
  }
  return body;
}

async function handleChannel(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';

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

  if (!apiKey) {
    /* v4.4 · 공식 키가 없어도 공개 채널 페이지에서 읽어 온다 */
    const fb = await publicChannelFallback(spec, input, max);
    if (fb) return jsonResponse(fb);
    return jsonResponse({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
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
    /* v4.4 · 키 오류·할당량 초과·검색 실패면 공개 페이지로 이어 받는다 */
    const fb = await publicChannelFallback(spec, input, max);
    if (fb) return jsonResponse(fb);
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

  if (!videos.length) {
    /* v4.4 · 채널은 찾았는데 업로드 목록이 비면 공개 페이지로 이어 받는다 */
    const fb = await publicChannelFallback(spec, input, max);
    if (fb && fb.videos && fb.videos.length) return jsonResponse(fb);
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

/* ------------------------------------------------------------------
   v3.0 · /api/trends — YouTube 인기 급상승(chart=mostPopular)
   - 국가(US·JP·KR 등)와 카테고리를 한 번에 받아 온다.
   - 카테고리 ID는 지역마다 다를 수 있어 videoCategories로 이름을 함께 붙인다.
   - 15분 캐시(cf.cacheTtl)로 쿼터를 아낀다.
   ------------------------------------------------------------------ */
const TREND_CACHE_TTL = 900;

function cleanText(s, n) {
  return String(s || '').replace(/\s+/g, ' ').trim().slice(0, n || 300);
}

async function ytJson(path, apiKey, ttl) {
  try {
    const res = await fetch('https://www.googleapis.com/youtube/v3/' + path, { cf: { cacheTtl: ttl || TREND_CACHE_TTL } });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  } catch (e) {
    return { ok: false, status: 502, data: { error: { message: e.message || 'network error' } } };
  }
}

async function categoryMap(region, apiKey) {
  const r = await ytJson(`videoCategories?part=snippet&regionCode=${encodeURIComponent(region)}&key=${encodeURIComponent(apiKey)}`, apiKey);
  const map = {};
  if (r.ok && Array.isArray(r.data.items)) {
    r.data.items.forEach((it) => {
      if (it && it.id) map[String(it.id)] = cleanText(it.snippet && it.snippet.title, 40);
    });
  }
  return map;
}

async function handleTrends(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  const u = new URL(request.url);
  const rawRegions = String(u.searchParams.get('region') || u.searchParams.get('regions') || 'US,JP,KR');
  const regions = Array.from(new Set(rawRegions.split(',').map((x) => x.trim().toUpperCase()).filter((x) => /^[A-Z]{2}$/.test(x)))).slice(0, 4);
  if (!regions.length) return jsonResponse({ ok: false, error: 'region은 US, JP, KR 같은 두 글자 국가 코드입니다.' }, 400);
  let max = parseInt(u.searchParams.get('max') || '20', 10) || 20;
  max = Math.max(5, Math.min(50, max));

  if (!apiKey) {
    /* v4.4 · 공식 키가 없어도 공개 검색으로 실제 영상을 계속 보여 준다 */
    const fb = await publicTrendsFallback(regions, max);
    if (fb && fb.ok) return jsonResponse(fb);
    return jsonResponse({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
  }

  const out = {};
  const errors = [];
  let quotaExceeded = false;
  for (const region of regions) {
    const cats = await categoryMap(region, apiKey);
    const r = await ytJson(
      `videos?part=snippet,statistics&chart=mostPopular&maxResults=${max}&regionCode=${encodeURIComponent(region)}&key=${encodeURIComponent(apiKey)}`,
      apiKey
    );
    if (!r.ok) {
      const reason = r.data && r.data.error && (r.data.error.errors || [])[0] && r.data.error.errors[0].reason;
      if (reason === 'quotaExceeded') quotaExceeded = true;
      errors.push({ region, status: r.status, message: (r.data && r.data.error && r.data.error.message) || `HTTP ${r.status}` });
      out[region] = { region, items: [], ok: false, error: errors[errors.length - 1].message };
      continue;
    }
    const items = (r.data.items || []).map((v) => {
      const sn = v.snippet || {};
      const st = v.statistics || {};
      const cid = String(sn.categoryId || '');
      return {
        region,
        videoId: v.id || '',
        url: 'https://www.youtube.com/watch?v=' + (v.id || ''),
        title: cleanText(sn.title, 140),
        channelTitle: cleanText(sn.channelTitle, 60),
        categoryId: cid,
        category: cats[cid] || ('카테고리 ' + (cid || '?')),
        publishedAt: String(sn.publishedAt || '').slice(0, 10),
        views: Number(st.viewCount || 0),
        likes: Number(st.likeCount || 0),
        comments: Number(st.commentCount || 0),
        tags: (sn.tags || []).slice(0, 6).map((t) => cleanText(t, 24)),
        description: cleanText(sn.description, 220),
      };
    });
    out[region] = {
      region,
      ok: true,
      items,
      categories: Object.keys(cats).map((id) => ({ id, name: cats[id] })).sort((a, b) => a.name.localeCompare(b.name)),
    };
  }

  const total = Object.keys(out).reduce((a, k) => a + out[k].items.length, 0);
  /* v4.4 · 일부 지역만 실패했으면 그 지역만 공개 검색으로 채운다 */
  if (total) {
    const empty = regions.filter((rg) => !out[rg] || !out[rg].items.length);
    if (empty.length) {
      const fb = await publicTrendsFallback(empty, max);
      if (fb && fb.ok) {
        empty.forEach((rg) => {
          if (fb.regions[rg] && fb.regions[rg].items.length) out[rg] = fb.regions[rg];
        });
        const merged = Object.keys(out).reduce((a, k) => a + out[k].items.length, 0);
        const res = jsonResponse({
          ok: true,
          source: 'youtube-data-api + youtube-public-search',
          degraded: true,
          note: '일부 국가는 공개 검색 결과로 채웠습니다.',
          fetchedAt: new Date().toISOString(),
          regions: out,
          total: merged,
          discontinuities: errors,
        });
        return res;
      }
    }
  }
  if (!total) {
    const fb = await publicTrendsFallback(regions, max);
    if (fb && fb.ok) {
      fb.discontinuities = errors.concat(fb.discontinuities || []);
      return jsonResponse(fb);
    }
    return jsonResponse({
      ok: false,
      code: quotaExceeded ? 'quota_exceeded' : 'youtube_failed',
      error: quotaExceeded
        ? 'YouTube API 일일 할당량이 소진되었습니다. 할당량이 회복되면 실제 트렌드를 다시 불러옵니다.'
        : ('YouTube 인기 영상을 불러오지 못했습니다. ' + (errors[0] ? errors[0].message : '')),
      errors,
    }, quotaExceeded ? 429 : 502);
  }
  return jsonResponse({
    ok: true,
    source: 'youtube-data-api · videos.chart=mostPopular',
    fetchedAt: new Date().toISOString(),
    regions: out,
    total,
    discontinuities: errors,
  });
}

/* ------------------------------------------------------------------
   v4.3 · GET /api/yt/search — 키워드로 실제 유튜브 상위 영상(썸네일·제목·채널·조회수)
   - 06 썸네일 배틀룸에서 실제 경쟁 썸네일 3개와 내 시안을 나란히 놓고 비교한다.
   - search 1회가 할당량 100을 쓰므로 쿼리·페이지 단위로 30분 캐시하고,
     '다른 3개'는 nextPageToken으로 이어 받는다.
   ------------------------------------------------------------------ */
const YT_SEARCH_TTL = 1800;
const YT_SEARCH_MEM = new Map();   /* 같은 isolate 안에서 즉시 재사용 */
const YT_SEARCH_MEM_MAX = 40;

function ytDurationText(iso) {
  const m = String(iso || '').match(/^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$/);
  if (!m) return '';
  const sec = (parseInt(m[1] || 0, 10) * 86400) + (parseInt(m[2] || 0, 10) * 3600) + (parseInt(m[3] || 0, 10) * 60) + parseInt(m[4] || 0, 10);
  const h = Math.floor(sec / 3600), mm = Math.floor((sec % 3600) / 60), ss = sec % 60;
  return h ? (h + ':' + String(mm).padStart(2, '0') + ':' + String(ss).padStart(2, '0')) : (mm + ':' + String(ss).padStart(2, '0'));
}

async function innertubeSearch(q, opts) {
  /* v4.3 · 키 없이도 실제 유튜브 검색 결과를 얻는 공개 경로(WEB 클라이언트).
     Data API 키가 막히거나(401/403) 할당량이 없을 때 이 경로로 이어 받는다.
     v4.4 · 지역(gl)·언어(hl)를 넘겨 07 블루오션 대체 목록도 지역에 맞게 받는다. */
  const gl = String((opts && opts.gl) || 'KR').toUpperCase();
  const hl = String((opts && opts.hl) || 'ko');
  try {
    const res = await fetch('https://www.youtube.com/youtubei/v1/search?prettyPrint=false', {
      method: 'POST',
      headers: {
        'content-type': 'application/json',
        'user-agent': UA,
        'origin': 'https://www.youtube.com',
        'accept-language': 'ko-KR,ko;q=0.9,en;q=0.8',
      },
      body: JSON.stringify({
        context: { client: { clientName: 'WEB', clientVersion: '2.20240304.00.00', hl: hl, gl: gl } },
        query: q,
      }),
      cf: { cacheTtl: YT_SEARCH_TTL, cacheEverything: true },
    });
    if (!res.ok) return { items: [], reason: 'HTTP ' + res.status };
    const data = await res.json().catch(() => ({}));
    const secs = (((data.contents || {}).twoColumnSearchResultsRenderer || {}).primaryContents || {}).sectionListRenderer;
    const list = (secs && secs.contents) || [];
    const items = [];
    list.forEach((sec) => {
      ((sec.itemSectionRenderer || {}).contents || []).forEach((it) => {
        const v = it.videoRenderer;
        if (!v || !v.videoId) return;
        const titleRuns = ((v.title || {}).runs || []);
        const title = cleanText(titleRuns.length ? titleRuns.map((x) => x.text || '').join('') : ((v.title || {}).simpleText || ''), 120);
        const owner = (((v.ownerText || {}).runs || [])[0] || {}).text || (((v.longBylineText || {}).runs || [])[0] || {}).text || '';
        const viewRaw = String(((v.viewCountText || {}).simpleText) || (((v.shortViewCountText || {}).simpleText) || ''));
        const mMan = viewRaw.match(/([\d,.]+)\s*만/);
        const mEok = viewRaw.match(/([\d,.]+)\s*억/);
        const mNum = viewRaw.replace(/[^\d]/g, '');
        let views = mNum ? parseInt(mNum, 10) : 0;
        if (mMan) views = Math.round(parseFloat(mMan[1].replace(/,/g, '')) * 10000);
        if (mEok) views = Math.round(parseFloat(mEok[1].replace(/,/g, '')) * 100000000);
        items.push({
          videoId: v.videoId,
          url: 'https://www.youtube.com/watch?v=' + v.videoId,
          title,
          channelTitle: cleanText(owner, 60),
          channelId: '',
          publishedAt: '',
          publishedText: cleanText(((v.publishedTimeText || {}).simpleText || ''), 20),
          thumb: 'https://i.ytimg.com/vi/' + v.videoId + '/mqdefault.jpg',
          thumbHq: 'https://i.ytimg.com/vi/' + v.videoId + '/hqdefault.jpg',
          views,
          viewsText: views >= 10000 ? (Math.round(views / 10000) + '만회') : (views >= 1000 ? (Math.round(views / 1000) + '천회') : (views ? views + '회' : '조회수 비공개')),
          duration: cleanText(((v.lengthText || {}).simpleText || ''), 12),
        });
      });
    });
    return { items, reason: items.length ? '' : 'empty' };
  } catch (e) {
    return { items: [], reason: e.message || 'innertube error' };
  }
}

async function handleYtSearch(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  const u = new URL(request.url);
  const q = cleanText(u.searchParams.get('q') || '', 80);
  if (!q) return jsonResponse({ ok: false, code: 'missing_query', error: '검색어가 비어 있습니다.' }, 400);
  const n = Math.min(6, Math.max(3, parseInt(u.searchParams.get('n') || '3', 10) || 3));
  const pt = cleanText(u.searchParams.get('pt') || '', 180);
  const off = /^off:(\d+)$/.test(pt) ? Math.max(0, parseInt(pt.slice(4), 10) || 0) : 0;

  const memKey = q.toLowerCase() + '|' + n + '|' + pt;
  const cacheKey = new Request('https://yt-search.zzirit-pd.invalid/' + encodeURIComponent(memKey), { method: 'GET' });
  const cachedMem = YT_SEARCH_MEM.get(memKey);
  if (cachedMem && Date.now() - cachedMem.at < YT_SEARCH_TTL * 1000) {
    return jsonResponse(Object.assign({}, cachedMem.body, { cached: 'memory' }));
  }
  try {
    if (typeof caches !== 'undefined' && caches.default) {
      const hit = await caches.default.match(cacheKey);
      if (hit) {
        const body = await hit.json();
        return jsonResponse(Object.assign({}, body, { cached: 'edge' }));
      }
    }
  } catch (_) { /* 캐시 없이 진행 */ }

  let items = [];
  let source = '';
  let nextPageToken = '';
  let dataApiError = '';

  /* ① YouTube Data API (키가 있으면) */
  if (apiKey) {
    let searchPath = 'search?part=snippet&type=video&order=relevance&maxResults=' + n +
      '&regionCode=KR&relevanceLanguage=ko&q=' + encodeURIComponent(q) +
      '&key=' + encodeURIComponent(apiKey);
    if (pt && !/^off:/.test(pt)) searchPath += '&pageToken=' + encodeURIComponent(pt);
    const s = await ytJson(searchPath, apiKey, YT_SEARCH_TTL);
    if (s.ok) {
      const rawItems = (s.data.items || []).filter((it) => it && it.id && it.id.videoId).slice(0, n);
      const ids = rawItems.map((it) => it.id.videoId);
      const stats = {};
      if (ids.length) {
        /* 조회수·길이는 search 응답에 없으므로 videos 한 번 더(1 unit) */
        const v = await ytJson('videos?part=statistics,contentDetails&id=' + ids.join(',') + '&key=' + encodeURIComponent(apiKey), apiKey, YT_SEARCH_TTL);
        if (v.ok && Array.isArray(v.data.items)) {
          v.data.items.forEach((it) => {
            if (!it || !it.id) return;
            const st = it.statistics || {};
            const cd = it.contentDetails || {};
            stats[it.id] = { views: Number(st.viewCount || 0), duration: ytDurationText(cd.duration) };
          });
        }
      }
      items = rawItems.map((it) => {
        const sn = it.snippet || {};
        const id = it.id.videoId;
        const st = stats[id] || {};
        const views = Number(st.views || 0);
        return {
          videoId: id,
          url: 'https://www.youtube.com/watch?v=' + id,
          title: cleanText(sn.title, 120),
          channelTitle: cleanText(sn.channelTitle, 60),
          channelId: String(sn.channelId || ''),
          publishedAt: String(sn.publishedAt || ''),
          thumb: 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg',
          thumbHq: 'https://i.ytimg.com/vi/' + id + '/hqdefault.jpg',
          views,
          viewsText: views >= 10000 ? (Math.round(views / 10000) + '만회') : (views >= 1000 ? (Math.round(views / 1000) + '천회') : (views ? views + '회' : '조회수 비공개')),
          duration: st.duration || '',
        };
      });
      if (items.length) {
        source = 'youtube-data-api · search';
        nextPageToken = (s.data && s.data.nextPageToken) || '';
      }
    } else {
      const reason = s.data && s.data.error && (s.data.error.errors || [])[0] && s.data.error.errors[0].reason;
      dataApiError = (s.data && s.data.error && s.data.error.message) || ('HTTP ' + s.status);
      if (reason === 'quotaExceeded') dataApiError = 'quota';
    }
  }

  /* ② 공개 검색 경로(Innertube) — 키가 막혔거나 없을 때 */
  if (!items.length) {
    const it = await innertubeSearch(q);
    if (it.items.length) {
      items = it.items.slice(off, off + n);
      source = 'youtube-public-search';
      nextPageToken = (off + n) < it.items.length ? ('off:' + (off + n)) : '';
    } else if (dataApiError === 'quota') {
      return jsonResponse({
        ok: false,
        code: 'quota_exceeded',
        error: '오늘 검색 할당량이 다 찼습니다. 잠시 뒤 다시 시도하면 실제 영상으로 바꿔 줍니다.',
      }, 429);
    } else {
      return jsonResponse({
        ok: false,
        code: 'youtube_failed',
        error: '유튜브 검색에 실패했습니다. ' + (it.reason || dataApiError || ''),
      }, 502);
    }
  }

  const body = {
    ok: true,
    source,
    query: q,
    fetchedAt: new Date().toISOString(),
    items,
    nextPageToken,
  };
  try {
    YT_SEARCH_MEM.set(memKey, { at: Date.now(), body });
    if (YT_SEARCH_MEM.size > YT_SEARCH_MEM_MAX) {
      const oldest = YT_SEARCH_MEM.keys().next().value;
      YT_SEARCH_MEM.delete(oldest);
    }
  } catch (_) { /* 무시 */ }
  try {
    if (typeof caches !== 'undefined' && caches.default) {
      await caches.default.put(cacheKey, new Response(JSON.stringify(body), { headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'max-age=' + YT_SEARCH_TTL } }));
    }
  } catch (_) { /* 무시 */ }
  return jsonResponse(body);
}

/* ------------------------------------------------------------------
   v3.0 · /api/video-context — 유튜브 URL 하나로 대본 재료를 모은다
   ① 영상 제목·설명·길이·통계(YouTube Data API)
   ② 공개 자막(youtube.com/watch 페이지의 captionTracks → timedtext) 시도
   ③ 실패하면 설명·고정 타임스탬프 라인의 챕터와 인기 댓글의 타임코드로 대체
   ------------------------------------------------------------------ */
const UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36';

function tsToSec(ts) {
  const p = String(ts || '').split(':').map((x) => parseInt(x, 10));
  if (p.some((n) => isNaN(n))) return 0;
  if (p.length === 3) return p[0] * 3600 + p[1] * 60 + p[2];
  if (p.length === 2) return p[0] * 60 + p[1];
  return p[0] || 0;
}

function chaptersFromText(text, from) {
  const lines = String(text || '').split(/\r?\n/);
  const out = [];
  lines.forEach((line) => {
    const m = line.match(/^\s*[\(\[\-–•]?\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[\)\]\-–—:]?\s*(.+)$/);
    if (!m) return;
    const label = cleanText(m[2], 90);
    if (!label) return;
    out.push({ t: tsToSec(m[1]), label, from: from || '설명' });
  });
  return out;
}

/* v3.3 · Innertube player API — watch HTML보다 Cloudflare IP 차단(429)이 덜하다.
   player 호출에 쓰는 공개 클라이언트 키는 소스에 두지 않는다(공개 저장소 비밀값 오탐 방지).
   우선순위: env.INNERTUBE_KEY → watch 페이지 HTML의 "INNERTUBE_API_KEY" 값 → 키 없이 호출.
   Android/iOS 클라이언트는 키 없이도 응답하는 경우가 많고, 실패하면 watch HTML 경로로 내려간다. */
let INNERTUBE_KEY_CACHE = '';
async function innertubePublicKey() {
  if (INNERTUBE_KEY_CACHE) return INNERTUBE_KEY_CACHE;
  try {
    const res = await fetch('https://www.youtube.com/watch?v=dQw4w9WgXcQ&hl=ko', {
      headers: { 'user-agent': UA, 'accept-language': 'ko-KR,ko;q=0.9', 'cookie': 'SOCS=CAI' },
      cf: { cacheTtl: 3600 },
    });
    if (res.ok) {
      const html = await res.text();
      const m = html.match(/"INNERTUBE_API_KEY"\s*:\s*"([^"]+)"/);
      if (m && m[1]) INNERTUBE_KEY_CACHE = m[1];
    }
  } catch (_) { /* 키 없이 시도 */ }
  return INNERTUBE_KEY_CACHE;
}

const INNERTUBE_CLIENTS = [
  /* ANDROID_VR: 2026년 기준 데이터센터 IP에서도 player 응답과 자막 본문이 살아 있는 경우가 많다 */
  { name: 'ANDROID_VR', version: '1.60.19', extra: { androidSdkVersion: 32, deviceMake: 'Oculus', deviceModel: 'Quest 3' }, ua: 'com.google.android.apps.youtube.vr.oculus/1.60.19 (Linux; U; Android 12; en_US; Quest 3) gzip' },
  { name: 'ANDROID', version: '19.09.37', extra: { androidSdkVersion: 30 }, ua: 'com.google.android.youtube/19.09.37 (Linux; U; Android 11) gzip' },
  { name: 'IOS', version: '19.09.3', extra: { deviceModel: 'iPhone16,2' }, ua: 'com.google.ios.youtube/19.09.3 (iPhone16,2; U; CPU iOS 17_4 like Mac OS X)' },
  { name: 'WEB', version: '2.20240304.00.00', extra: {}, ua: UA },
];

async function innertubePlayer(videoId, env, dbg) {
  const log = Array.isArray(dbg) ? dbg : [];
  const envKey = String((env && env.INNERTUBE_KEY) || '').trim();
  const key = envKey || await innertubePublicKey();
  log.push({ key: envKey ? 'env' : (key ? 'watch' : 'none'), keyLen: key.length });
  const base = 'https://www.youtube.com/youtubei/v1/player?prettyPrint=false';
  const url = key ? (base + '&key=' + encodeURIComponent(key)) : base;
  for (const c of INNERTUBE_CLIENTS) {
    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          'user-agent': c.ua,
          'accept-language': 'ko-KR,ko;q=0.9,en;q=0.8',
          'origin': 'https://www.youtube.com',
          'cookie': 'SOCS=CAI',
        },
        body: JSON.stringify({
          context: { client: Object.assign({ clientName: c.name, clientVersion: c.version, hl: 'ko', gl: 'KR' }, c.extra) },
          videoId,
          contentCheckOk: true,
          racyCheckOk: true,
        }),
      });
      if (!res.ok) { log.push({ client: c.name, status: res.status }); continue; }
      const data = await res.json().catch(() => null);
      const status = (data && data.playabilityStatus && data.playabilityStatus.status) || '';
      const tracks = data && data.captions && data.captions.playerCaptionsTracklistRenderer
        && data.captions.playerCaptionsTracklistRenderer.captionTracks;
      log.push({ client: c.name, status: 200, play: status, tracks: Array.isArray(tracks) ? tracks.length : 0 });
      if (Array.isArray(tracks) && tracks.length) return { tracks, client: c.name };
      } catch (e) { log.push({ client: c.name, err: String((e && e.message) || e).slice(0, 60) }); }
  }
  return null;
}

function decodeEntities(str) {
  return String(str || '')
    .replace(/<[^>]+>/g, '')
    .replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&apos;/g, "'")
    .replace(/&#(\d+);/g, (m, d) => String.fromCharCode(parseInt(d, 10)));
}

/* timedtext XML 두 형식: <p t="18640" d="3240">…</p> (format 3) · <text start="18.6">…</text> */
function parseTimedtextXml(xml) {
  const lines = [];
  const push = (t, raw) => {
    const text = cleanText(decodeEntities(raw), 300);
    if (!text) return;
    if (lines.length && lines[lines.length - 1].t === t) {
      lines[lines.length - 1].text = cleanText(lines[lines.length - 1].text + ' ' + text, 400);
      return;
    }
    lines.push({ t, text });
  };
  const reP = /<p[^>]*\bt="(\d+)"[^>]*>([\s\S]*?)<\/p>/g;
  let mm;
  while ((mm = reP.exec(xml))) push(Math.round(parseInt(mm[1], 10) / 1000), mm[2]);
  if (!lines.length) {
    const reT = /<text[^>]*start="([0-9.]+)"[^>]*>([\s\S]*?)<\/text>/g;
    while ((mm = reT.exec(xml))) push(Math.round(parseFloat(mm[1]) || 0), mm[2]);
  }
  return lines;
}

/* captionTracks(baseUrl 포함) → 줄 단위 자막. JSON3·timedtext XML 둘 다 읽는다. */
async function transcriptLinesFromTracks(tracks) {
  const pick = tracks.find((t) => /^ko/i.test(t.languageCode || '')) ||
    tracks.find((t) => /^en/i.test(t.languageCode || '')) ||
    tracks[0];
  if (!pick || !pick.baseUrl) return { ok: false, reason: '쓸 수 있는 자막 트랙이 없습니다.' };
  const lines = [];
  const hdr = { 'user-agent': UA, 'accept-language': 'ko-KR,ko;q=0.9' };
  let fmtReason = '';
  try {
    const tr = await fetch(pick.baseUrl + '&fmt=json3', { headers: hdr, cf: { cacheTtl: 600 } });
    if (!tr.ok) fmtReason = '자막 본문 응답 ' + tr.status;
    else {
      const txt = await tr.text();
      if (!txt.trim()) fmtReason = '자막 본문이 비어 있습니다.';
      else if (/<p[^>]*\bt="|<text[^>]*start=/.test(txt)) {
        /* fmt=json3를 요청해도 XML로 오는 경우가 있다 */
        parseTimedtextXml(txt).forEach((l) => lines.push(l));
      } else {
        let data = null;
        try { data = JSON.parse(txt); } catch (_) { fmtReason = 'JSON3 아님'; }
        (data && data.events || []).forEach((ev) => {
          if (!ev || !Array.isArray(ev.segs)) return;
          const text = cleanText(ev.segs.map((sg) => sg.utf8 || '').join(''), 300);
          if (!text) return;
          const t = Math.round((ev.tStartMs || 0) / 1000);
          if (lines.length && lines[lines.length - 1].t === t) {
            lines[lines.length - 1].text = cleanText(lines[lines.length - 1].text + ' ' + text, 400);
            return;
          }
          lines.push({ t, text });
        });
      }
    }
  } catch (e) { fmtReason = e.message || '자막 본문 요청 실패'; }
  if (!lines.length) {
    try {
      const tr2 = await fetch(pick.baseUrl, { headers: hdr, cf: { cacheTtl: 600 } });
      if (tr2.ok) {
        const xml = await tr2.text();
        parseTimedtextXml(xml).forEach((l) => lines.push(l));
      } else fmtReason += ' / XML ' + tr2.status;
    } catch (e) { fmtReason += ' / ' + (e.message || 'XML 실패'); }
  }
  if (!lines.length) return { ok: false, reason: '자막 본문을 읽지 못했습니다(' + (fmtReason || '형식 불명') + ')' };
  return {
    ok: true,
    language: pick.languageCode || '',
    auto: !!pick.kind && pick.kind === 'asr',
    lines,
    source: (pick.kind === 'asr' ? '자동 생성 자막' : '공개 자막') + (pick.languageCode ? ' (' + pick.languageCode + ')' : ''),
  };
}

async function fetchTranscript(videoId, env, dbg) {
  try {
    /* ① Innertube player(Android/iOS/WEB) → ② watch HTML 3경로 */
    let innertubeReason = '';
    try {
      const it = await innertubePlayer(videoId, env, dbg);
      if (it) {
        const r = await transcriptLinesFromTracks(it.tracks);
        if (r.ok) return Object.assign({}, r, { via: 'innertube-' + String(it.client).toLowerCase() });
        innertubeReason = r.reason;
      }
    } catch (e) { innertubeReason = e.message || 'innertube 실패'; }
    /* v3.0.1 · 자막 페이지는 호스트·헤더에 따라 차단(429)이 달라서 순서대로 시도한다.
       - www / m(모바일 UA) / nocookie 세 경로 → 실패하면 그 이유를 그대로 돌려준다. */
    const targets = [
      { url: 'https://www.youtube.com/watch?v=' + encodeURIComponent(videoId) + '&hl=ko', ua: UA },
      { url: 'https://m.youtube.com/watch?v=' + encodeURIComponent(videoId) + '&hl=ko', ua: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1' },
      { url: 'https://www.youtube-nocookie.com/watch?v=' + encodeURIComponent(videoId) + '&hl=ko', ua: UA },
    ];
    let html = '';
    let lastReason = '';
    for (const t of targets) {
      let res;
      try {
        res = await fetch(t.url, {
          headers: {
            'user-agent': t.ua,
            'accept': 'text/html,application/xhtml+xml',
            'accept-language': 'ko-KR,ko;q=0.9,en;q=0.8',
            'cookie': 'SOCS=CAI',
          },
          cf: { cacheTtl: 600 },
        });
      } catch (e) {
        lastReason = (e.message || 'network error');
        continue;
      }
      if (!res.ok) { lastReason = 'watch 페이지 응답 ' + res.status; continue; }
      const body = await res.text();
      if (/"captionTracks":/.test(body)) { html = body; break; }
      lastReason = '공개 자막 트랙이 없습니다(자막 미공개 또는 자동생성만 차단).';
    }
    if (!html) return { ok: false, reason: (lastReason || '자막 페이지를 읽지 못했습니다.') + (innertubeReason ? ' / innertube: ' + innertubeReason : '') };
    const pm = html.match(/"captionTracks":(\[.*?\])/s);
    if (!pm) return { ok: false, reason: '공개 자막 트랙이 없습니다(자막 미공개 또는 자동생성만 차단).' };
    let tracks = [];
    try { tracks = JSON.parse(pm[1]); } catch (_) { return { ok: false, reason: '자막 트랙 정보를 해석하지 못했습니다.' }; }
    if (!Array.isArray(tracks) || !tracks.length) return { ok: false, reason: '자막 트랙이 비어 있습니다.' };
    const body2 = await transcriptLinesFromTracks(tracks);
    if (!body2.ok) return { ok: false, reason: body2.reason + (innertubeReason ? ' / innertube: ' + innertubeReason : '') };
    return Object.assign({}, body2, { via: 'watch' });
    /* eslint-disable no-unreachable */
    const pick = tracks.find((t) => /^ko/i.test(t.languageCode || '')) ||
      tracks.find((t) => /^en/i.test(t.languageCode || '')) ||
      tracks[0];
    if (!pick || !pick.baseUrl) return { ok: false, reason: '쓸 수 있는 자막 트랙이 없습니다.' };
    const lines = [];
    const hdr = { 'user-agent': UA, 'accept-language': 'ko-KR,ko;q=0.9' };
    /* ① JSON3 → ② XML(기본 timedtext) → ③ 실패 사유 */
    let fmtReason = '';
    try {
      const tr = await fetch(pick.baseUrl + '&fmt=json3', { headers: hdr, cf: { cacheTtl: 600 } });
      if (!tr.ok) fmtReason = '자막 본문 응답 ' + tr.status;
      else {
        const txt = await tr.text();
        if (!txt.trim()) fmtReason = '자막 본문이 비어 있습니다.';
        else {
          let data = null;
          try { data = JSON.parse(txt); } catch (_) { fmtReason = 'JSON3 아님'; }
          (data && data.events || []).forEach((ev) => {
            if (!ev || !Array.isArray(ev.segs)) return;
            const text = cleanText(ev.segs.map((sg) => sg.utf8 || '').join(''), 300);
            if (!text) return;
            const t = Math.round((ev.tStartMs || 0) / 1000);
            if (lines.length && lines[lines.length - 1].t === t) {
              lines[lines.length - 1].text = cleanText(lines[lines.length - 1].text + ' ' + text, 400);
              return;
            }
            lines.push({ t, text });
          });
        }
      }
    } catch (e) { fmtReason = e.message || '자막 본문 요청 실패'; }
    if (!lines.length) {
      try {
        const tr2 = await fetch(pick.baseUrl, { headers: hdr, cf: { cacheTtl: 600 } });
        if (tr2.ok) {
          const xml = await tr2.text();
          const re = /<text[^>]*start="([0-9.]+)"[^>]*>([\s\S]*?)<\/text>/g;
          let mm;
          while ((mm = re.exec(xml))) {
            const t = Math.round(parseFloat(mm[1]) || 0);
            const text = cleanText(mm[2].replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&#39;/g, "'").replace(/&quot;/g, '"'), 300);
            if (!text) continue;
            if (lines.length && lines[lines.length - 1].t === t) {
              lines[lines.length - 1].text = cleanText(lines[lines.length - 1].text + ' ' + text, 400);
              continue;
            }
            lines.push({ t, text });
          }
        } else fmtReason += ' / XML ' + tr2.status;
      } catch (e) { fmtReason += ' / ' + (e.message || 'XML 실패'); }
    }
    if (!lines.length) return { ok: false, reason: '자막 본문을 읽지 못했습니다(' + (fmtReason || '형식 불명') + ')' };
    return {
      ok: true,
      language: pick.languageCode || '',
      auto: !!pick.kind && pick.kind === 'asr',
      lines,
      source: (pick.kind === 'asr' ? '자동 생성 자막' : '공개 자막') + (pick.languageCode ? ' (' + pick.languageCode + ')' : ''),
    };
  } catch (e) {
    return { ok: false, reason: e.message || '자막 요청 실패' };
  }
}

async function handleVideoContext(request, env) {
  const apiKey = (env && env.YOUTUBE_API_KEY) || '';
  if (!apiKey) {
    return jsonResponse({ ok: false, code: 'no_youtube_key', error: '서버에 YOUTUBE_API_KEY가 없습니다.' }, 501);
  }
  let rawUrl = '';
  if (request.method === 'GET') {
    const u = new URL(request.url);
    rawUrl = u.searchParams.get('url') || u.searchParams.get('videoId') || '';
  } else {
    let body = {};
    try { body = await request.json(); } catch (_) { return jsonResponse({ ok: false, error: '잘못된 JSON 요청입니다.' }, 400); }
    rawUrl = body.url || body.videoId || '';
  }
  const videoId = extractVideoId(rawUrl);
  if (!videoId) return jsonResponse({ ok: false, error: '올바른 유튜브 영상 URL이 아닙니다. 예: https://youtu.be/xxxxxxx' }, 400);

  const v = await ytJson(
    `videos?part=snippet,contentDetails,statistics&id=${encodeURIComponent(videoId)}&key=${encodeURIComponent(apiKey)}`,
    apiKey
  );
  if (!v.ok) return jsonResponse({ ok: false, error: (v.data && v.data.error && v.data.error.message) || ('YouTube API ' + v.status) }, v.status);
  const item = v.data && v.data.items && v.data.items[0];
  if (!item) return jsonResponse({ ok: false, error: '영상을 찾을 수 없습니다. 공개 영상인지 확인해 주세요.' }, 404);

  const sn = item.snippet || {};
  const st = item.statistics || {};
  const dur = parseDuration(item.contentDetails && item.contentDetails.duration);

  let comments = [];
  let commentsDisabled = false;
  const c = await ytJson(
    `commentThreads?part=snippet&videoId=${encodeURIComponent(videoId)}&order=relevance&maxResults=100&textFormat=plainText&key=${encodeURIComponent(apiKey)}`,
    apiKey
  );
  if (c.ok && Array.isArray(c.data.items)) {
    comments = c.data.items
      .map((it) => cleanText(it && it.snippet && it.snippet.topLevelComment && it.snippet.topLevelComment.snippet && it.snippet.topLevelComment.snippet.textDisplay, 400))
      .filter(Boolean);
  } else if (c.data && c.data.error && (c.data.error.errors || [])[0] && c.data.error.errors[0].reason === 'commentsDisabled') {
    commentsDisabled = true;
  }

  const description = String(sn.description || '');
  const descChapters = chaptersFromText(description, '설명');
  const commentChapters = [];
  comments.forEach((txt) => {
    const found = chaptersFromText(txt, '댓글');
    found.forEach((f) => { if (commentChapters.length < 20) commentChapters.push(f); });
  });
  let chapters = descChapters.slice(0, 40);
  const seen = new Set(chapters.map((x) => x.t + '|' + x.label));
  commentChapters.forEach((x) => {
    const k = x.t + '|' + x.label;
    if (!seen.has(k) && chapters.length < 40) { seen.add(k); chapters.push(x); }
  });
  chapters.sort((a, b) => a.t - b.t);

  const transcriptDbg = [];
  const transcript = await fetchTranscript(videoId, env, transcriptDbg);

  const mmss = (sec) => {
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`;
  };

  const ctx = [];
  ctx.push('[영상] ' + cleanText(sn.title, 140));
  ctx.push('[채널] ' + cleanText(sn.channelTitle, 60) + ' · ' + String(sn.publishedAt || '').slice(0, 10) + ' · 길이 ' + (dur ? mmss(dur) : '?') + ' · 조회 ' + Number(st.viewCount || 0).toLocaleString('en-US'));
  if (description.trim()) {
    ctx.push('');
    ctx.push('[설명]');
    ctx.push(description.slice(0, 3000));
  }
  if (chapters.length) {
    ctx.push('');
    ctx.push('[챕터·타임코드]');
    chapters.forEach((ch) => ctx.push(mmss(ch.t) + ' ' + ch.label + ' (' + ch.from + ')'));
  }
  if (transcript.ok) {
    ctx.push('');
    ctx.push('[자막 — ' + transcript.source + ']');
    transcript.lines.forEach((l) => ctx.push(mmss(l.t) + ' ' + l.text));
  }
  if (comments.length) {
    ctx.push('');
    ctx.push('[인기 댓글 중 타임코드·반응이 있는 것]');
    comments.slice(0, 30).forEach((txt) => ctx.push('- ' + cleanText(txt, 200)));
  }
  let contextText = ctx.join('\n');
  if (contextText.length > 16000) contextText = contextText.slice(0, 16000) + '\n…(이하 생략)';

  return jsonResponse({
    ok: true,
    source: 'youtube-data-api' + (transcript.ok ? ' + timedtext(' + (transcript.via || 'watch') + ')' : ''),
    fetchedAt: new Date().toISOString(),
    video: {
      videoId,
      url: 'https://www.youtube.com/watch?v=' + videoId,
      title: sn.title || '',
      channelTitle: sn.channelTitle || '',
      publishedAt: String(sn.publishedAt || '').slice(0, 10),
      duration: dur,
      durationLabel: dur ? mmss(dur) : '',
      views: Number(st.viewCount || 0),
      likes: Number(st.likeCount || 0),
      comments: Number(st.commentCount || 0),
      description,
    },
    chapters,
    transcript: transcript.ok ? { lines: transcript.lines, source: transcript.source, language: transcript.language, auto: transcript.auto, via: transcript.via || '', count: transcript.lines.length } : null,
    transcriptReason: transcript.ok ? '' : transcript.reason,
    transcriptDebug: transcriptDbg.slice(0, 8),
    comments,
    commentsDisabled,
    commentHighlights: comments.filter((t) => /\d{1,2}:\d{2}/.test(t)).slice(0, 10),
    contextText,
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

  /* v4.2.2 · AI 엔드포인트는 IP당 분당 12회로 더 좁게 막는다 */
  const aiRl = await aiRateLimit(request, env);
  if (aiRl) {
    const res = jsonResponse({
      ok: false,
      code: 'ai_rate_limited',
      error: 'AI 요청이 잠깐 몰렸습니다. ' + aiRl.retryAfter + '초 뒤에 다시 시도해 주세요. (같은 네트워크에서 분당 ' + aiRl.cap + '회까지)',
      retryAfter: aiRl.retryAfter,
    }, 429);
    res.headers.set('retry-after', String(aiRl.retryAfter));
    return res;
  }

  if (request.method === 'GET' && (path === '' || path === '/api/health' || path === '/api/generate')) {
    return jsonResponse({
      ok: true,
      service: 'zzirit-pd-api',
      version: '4.5.1',
      capabilities: ['text', 'vision', 'youtube-trends', 'video-context', 'transcript', 'transcript-innertube', 'tv-writer', 'cloud-sync', 'daily-cache', 'recovery-reset', 'collab-real-channel', 'genre-grammar', 'angle-dedupe', 'one-tap-flow', 'four-step-flow', 'progressive-disclosure', 'output-sanitizer', 'single-metric-state', 'local-mirror',
        'studio-package', 'long-form-act', 'act-context-carry', 'local-mirror-3view', 'manual-ai-diagnosis',
        'act-legacy-recover', 'mirror-fit-height', 'diag-loading-state', 'ideas-55s',
        'json-mode', 'json-repair', 'json-mode-fallback', 'act-table-guard', 'modal-backdrop', 'news-v41-v40', 'minutes-180-cap',
        'four-tab-ia', 'workspace-steps', 'yt-cache-24h', 'empty-state-escape', 'form-diet',
        'act-meta-scene-filter', 'modal-viewport-center', 'ai-ip-ratelimit', 'login-lockout',
        'yt-search-rivals', 'yt-search-innertube', 'ui-diet', 'creator-words',
        'trend-public-fallback', 'channel-public-fallback', 'web-prompter', 'editor-cue-sheet',
        'sticky-tab-fix', 'creator-words-v45', 'footer-status-sync', 'mirror-sticky-below-bar', 'personal-key-test-label'],
      db: await dbStatus(env),
      hasKey: geminiKeys(env).length > 0,
      aiKeys: geminiKeys(env).length,
      keyFallback: geminiKeys(env).length > 1,
      hasYoutubeKey: Boolean(env && env.YOUTUBE_API_KEY),
      models: MODEL_CHAIN,
      endpoints: [
        '/api/health', '/api/generate', '/api/angles', '/api/youtube', '/api/channel', '/api/trends', '/api/yt/search', '/api/video-context',
        '/api/auth/register', '/api/auth/login', '/api/auth/logout', '/api/auth/me',
        '/api/auth/change-password', '/api/auth/recovery-code', '/api/auth/reset-password', '/api/auth/delete',
        '/api/sync/pull', '/api/sync/push',
        '/api/studio/package', '/api/studio/diagnose'
      ],
      auth: { hash: 'PBKDF2-SHA256', iterations: PBKDF2_ITERATIONS, session: 'db-token', sessionDays: Math.round(SESSION_TTL_MS / 86400000), recovery: 'one-time-code', reset: true, delete: true },
      rateLimit: { windowSec: RL_WINDOW, generatePerMinute: RL_CAP['/api/generate'], otherPerMinute: RL_CAP.default, aiPerMinute: AI_RL_CAP, loginMaxFails: LOGIN_MAX_FAILS, loginLockMinutes: Math.round(LOGIN_LOCK_MS / 60000) },
    });
  }
  if (request.method === 'POST' && path.indexOf('/api/auth/') === 0) {
    return handleAuth(request, env, path);
  }
  if (request.method === 'GET' && path === '/api/auth/me') {
    return handleMe(request, env);
  }
  if (request.method === 'GET' && path === '/api/sync/pull') {
    return handlePull(request, env);
  }
  if (request.method === 'POST' && path === '/api/sync/push') {
    return handlePush(request, env);
  }
  if (request.method === 'POST' && path === '/api/generate') {
    return handleGenerate(request, env);
  }
  if (request.method === 'POST' && path === '/api/studio/package') {
    return handleStudioPackage(request, env);
  }
  if (request.method === 'POST' && path === '/api/studio/diagnose') {
    return handleStudioDiagnose(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/angles') {
    return handleAngles(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/youtube') {
    return handleYoutube(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/channel') {
    return handleChannel(request, env);
  }
  if (request.method === 'GET' && path === '/api/trends') {
    return handleTrends(request, env);
  }
  if (request.method === 'GET' && path === '/api/yt/search') {
    return handleYtSearch(request, env);
  }
  if ((request.method === 'GET' || request.method === 'POST') && path === '/api/video-context') {
    return handleVideoContext(request, env);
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
