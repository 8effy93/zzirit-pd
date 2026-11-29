/* ============================================================
   찌릿PD · Gemini 프록시 (Cloudflare Pages Function)
   POST /api/generate  { prompt, system?, model?, temperature?, maxOutputTokens? }
   → { ok, text, model, usage, finishReason }

   키는 서버 환경변수 GEMINI_API_KEY에만 둡니다. 브라우저로 나가지 않습니다.
   키가 없으면 501을 돌려주고, 프론트엔드는 조용히 사용자 키 → 내장 엔진으로
   폴백합니다.
   ============================================================ */

const ALLOWED_MODELS = ['gemini-2.5-flash', 'gemini-2.5-flash-lite', 'gemini-2.5-pro'];
const MAX_PROMPT_CHARS = 30000;
const MAX_SYSTEM_CHARS = 8000;
const ENDPOINT = 'https://generativelanguage.googleapis.com/v1beta/models/';

function json(body, status, cache) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': cache || 'no-store'
    }
  });
}

function clamp(n, min, max, fallback) {
  const v = typeof n === 'number' && isFinite(n) ? n : fallback;
  return Math.max(min, Math.min(max, v));
}

function safeMessage(msg, key) {
  const s = String(msg || '알 수 없는 오류');
  return key ? s.split(key).join('***') : s;
}

export async function onRequestGet(context) {
  const env = (context && context.env) || {};
  return json({
    ok: true,
    hasKey: !!env.GEMINI_API_KEY,
    models: ALLOWED_MODELS
  });
}

export async function onRequestOptions() {
  return new Response(null, {
    status: 204,
    headers: { 'Allow': 'GET, POST, OPTIONS' }
  });
}

export async function onRequestPost(context) {
  const { request, env } = context || {};
  const key = env && env.GEMINI_API_KEY;

  if (!key) {
    return json({
      ok: false,
      code: 'no-server-key',
      error: '서버에 GEMINI_API_KEY가 없습니다. Cloudflare Pages → Settings → Environment variables에서 추가하세요.'
    }, 501);
  }

  let body;
  try {
    body = await request.json();
  } catch (err) {
    return json({ ok: false, code: 'bad-json', error: 'JSON 본문이 필요합니다.' }, 400);
  }

  const prompt = String((body && body.prompt) || '').trim();
  if (!prompt) {
    return json({ ok: false, code: 'empty-prompt', error: 'prompt가 비어 있습니다.' }, 400);
  }
  if (prompt.length > MAX_PROMPT_CHARS) {
    return json({
      ok: false,
      code: 'prompt-too-long',
      error: '입력이 너무 깁니다. ' + MAX_PROMPT_CHARS.toLocaleString('en-US') + '자 이하로 줄여 주세요.'
    }, 413);
  }

  const model = ALLOWED_MODELS.indexOf(body.model) >= 0 ? body.model : 'gemini-2.5-flash';
  const temperature = clamp(body.temperature, 0, 1.5, 0.9);
  const maxOutputTokens = Math.round(clamp(body.maxOutputTokens, 128, 8192, 2600));

  const payload = {
    contents: [{ role: 'user', parts: [{ text: prompt }] }],
    generationConfig: { temperature, topP: 0.95, maxOutputTokens }
  };
  const system = String((body && body.system) || '').trim();
  if (system) {
    payload.systemInstruction = { parts: [{ text: system.slice(0, MAX_SYSTEM_CHARS) }] };
  }

  let res;
  try {
    res = await fetch(ENDPOINT + encodeURIComponent(model) + ':generateContent?key=' + encodeURIComponent(key), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
  } catch (err) {
    return json({ ok: false, code: 'upstream-network', error: 'Gemini API에 연결하지 못했습니다.' }, 502);
  }

  const raw = await res.text();
  let data = {};
  try { data = JSON.parse(raw); } catch (err) { data = {}; }

  if (!res.ok) {
    const upstream = data && data.error ? data.error : {};
    const msg = safeMessage(upstream.message || ('Gemini HTTP ' + res.status), key);
    const status = res.status === 429 ? 429 : res.status === 400 ? 400 : 502;
    return json({
      ok: false,
      code: 'gemini-' + res.status,
      error: msg,
      detail: upstream.status || null
    }, status);
  }

  const cand = (data.candidates || [])[0];
  const text = cand && cand.content && cand.content.parts
    ? cand.content.parts.map(part => part.text || '').join('\n').trim()
    : '';

  if (!text) {
    const reason = (cand && cand.finishReason) || (data.promptFeedback && data.promptFeedback.blockReason) || 'empty-response';
    return json({
      ok: false,
      code: 'empty-response',
      error: 'Gemini가 빈 응답을 돌려줬습니다. (' + reason + ') — 프롬프트를 조금 바꿔 다시 시도하세요.',
      finishReason: reason
    }, 502);
  }

  return json({
    ok: true,
    text,
    model,
    finishReason: (cand && cand.finishReason) || null,
    usage: data.usageMetadata || null
  });
}
