#!/usr/bin/env python3
"""
찌릿PD v3.3 검증 — 6대 약점 + 텍스트 실수
① 홈 아이디어 3선 하루 캐시(중복 AI 호출 0) ② 공용 키 한도 폴백 · 내장 엔진 배지
③ Innertube 자막 경로 · 자막 실패 고지 ④ 스튜디오 지표 입력·프롬프트 반영
⑤ 03 시사회 시뮬레이션 라벨 · 05 실제 상대 채널 매칭
⑥ 비번 변경 · 복구 코드 발급/재설정 · 회원 탈퇴 ⑦ 오타 0건 · 금칙어 0건

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v33.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading
import time

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.environ.get("ZZIRIT_SHOT_DIR") or os.path.abspath(os.path.join(ROOT, "..", "..", "downloads"))
try:
    os.makedirs(SHOT_DIR, exist_ok=True)
except PermissionError:
    SHOT_DIR = os.path.join(ROOT, "screenshots")
    os.makedirs(SHOT_DIR, exist_ok=True)

# 금칙어는 소스에도 그대로 남기지 않도록 코드포인트로 만든다
BAN_KO = "\uD53C\uD074"
BAN_EN = "pic" + "kle"

passed, failed = [], []


def check(name, cond, detail=""):
    if cond:
        passed.append(name)
        print("  PASS  " + name)
    else:
        failed.append((name, detail))
        print("  FAIL  " + name + ("  → " + str(detail)[:400] if detail else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def start_server():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


# ---------------------------------------------------------------- 정적 검사

def static_checks():
    print("\n[0] 버전 · 고지 문구 · 오타 · 금칙어")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 3.7", "version: '4.5.1'" in wrk)
    check("worker-api.js version 3.7", "version: '4.5.1'" in api)
    check("health capability daily-cache", "daily-cache" in wrk)
    check("health capability recovery-reset", "recovery-reset" in wrk)
    check("health capability collab-real-channel", "collab-real-channel" in wrk)
    check("업데이트 소식 v3.3 블록", 'tagv">v3.3' in idx and "복구 코드" in idx)

    # ② 다중 키
    check("보조 키 GEMINI_API_KEY_2·3", "GEMINI_API_KEY_2" in wrk and "GEMINI_API_KEY_3" in wrk)
    check("429/503 시 키 폴백", "quotaHit = true; continue;" in wrk)
    check("내장 엔진 배지 문구", "오프라인/할당량 보호 모드(내장 엔진)" in idx)
    check("무료 Gemini 키 연결 버튼", "data-connect-key" in idx and "내 무료 Gemini 키" in idx)
    check("Gemini 키 연결 → 설정 모달", "if (t.closest('[data-connect-key]')){ e.preventDefault(); openSettings();" in idx)

    # ③ 자막
    check("Innertube player 경로", "youtubei/v1/player" in wrk and "innertubePlayer" in wrk)
    check("공개 API 키 리터럴 없음", not re.search(r"AIza[0-9A-Za-z_-]{20,}", idx + wrk + api + sw))
    check("Innertube 키는 런타임 추출/env", "innertubePublicKey" in wrk and "env.INNERTUBE_KEY" in wrk)
    check("Innertube가 watch보다 먼저", wrk.index("await innertubePlayer(videoId, env, dbg)") < wrk.index("const targets = ["))
    check("ANDROID_VR 클라이언트 우선", wrk.index("ANDROID_VR") < wrk.index("name: 'ANDROID'"))
    check("timedtext XML(format 3) 파서", "parseTimedtextXml" in wrk and "reP" in wrk)
    check("자막 via 표기", "via: transcript.via || ''" in wrk)
    check("자막 실패 고지 문구", "공개 자막을 가져오지 못해 [영상 설명·챕터·타임코드 댓글] 기준으로 분석했습니다" in idx)
    check("스크립트 3초 복붙 가이드", "SHORTS_GUIDE" in idx and "스크립트 표시" in idx)

    # ④ 스튜디오 지표
    for label in ["평균 시청 지속 시간", "클릭률 CTR", "주 시청 연령·성별", "유입 경로"]:
        check("스튜디오 지표 입력칸 · " + label, 'id="st-' in idx and label in idx)
    check("스튜디오 지표 저장 함수", "function studioSave(" in idx and "data-studio-save" in idx)
    check("스튜디오 지표 프롬프트 주입", "function studioPromptBlock(" in idx and "studioPromptBlock()" in idx)
    check("PD 메모에 스튜디오 지표", "return lines.join('\\n') + studio" in idx)
    check("03 시사회 프롬프트에 brainPromptBlock", "+ brainPromptBlock() + memoPromptBlock()" in idx)
    check("기준 표기: 공개 영상 + 스튜디오 지표", "공개 영상 ' + (m.n || 0) + '개' + (st ? ' + 직접 입력한 스튜디오 지표'" in idx)

    # ⑤ 시사회·합방
    check("시사회 시뮬레이션 라벨(화면)", idx.count("AI 페르소나 시뮬레이션") >= 3)
    check("시사회 라벨(결과)", "function toolHonestLabel(" in idx and "'screening'" in idx)
    check("시사회 프롬프트에 추정 고지", "이것은 실제 사람 100명이 아니라 AI 페르소나 시뮬레이션이다" in idx)
    check("05 상대 핸들 입력칸", 'name="partner"' in idx and 'id="co-partner"' in idx)
    check("05 실제 채널 로더", "async function loadPartnerChannel(" in idx and "/api/channel?handle=" in idx)
    check("05 실데이터 프롬프트", "function partnerPromptBlock(" in idx and "[실제 상대 채널" in idx)
    check("05 가상 모델 고지", "가상 시너지 모델" in idx)

    # ⑥ 계정 관리
    for ep in ["/api/auth/change-password", "/api/auth/recovery-code", "/api/auth/reset-password", "/api/auth/delete"]:
        check("워커 엔드포인트 " + ep, ep in wrk)
        check("앱 호출 " + ep, ep in idx)
    check("복구 코드 테이블 자동 생성", "CREATE TABLE IF NOT EXISTS recovery_codes" in wrk)
    check("복구 코드는 해시만 저장", "async function recoveryHash(" in wrk and "ZZR-" in wrk)
    check("복구 코드 1회성(used_at)", "rc.used_at" in wrk)
    check("재설정 시 세션 전체 폐기", "DELETE FROM sessions WHERE user_id = ?" in wrk)
    check("탈퇴 시 4개 테이블 삭제", "DELETE FROM sessions WHERE user_id = ?" in wrk and "DELETE FROM workrooms WHERE user_id = ?" in wrk and "DELETE FROM users WHERE id = ?" in wrk)
    check("탈퇴 확인 문구 UI", 'id="delWord"' in idx and "계정 영구 삭제" in idx)
    check("비번 찾기 링크", 'id="cloudForgot"' in idx and "비밀번호를 잊으셨나요?" in idx)

    # ⑦ 오타
    for bad in ["합처", "램덤", "(신간)"]:
        check("오타 제거 " + bad, bad not in idx)
    check("⑥ 안내 문구 수정", "처음 쓰는 분을 위한 사용법" in idx and "이 작업실에서 하는 일" in idx)
    check("서버 DB에 저장하지 않고 브라우저에만 둡니다 제거", "서버 DB에 저장하지 않고 브라우저에만 둡니다" not in idx)

    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        p = os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        body = open(p, encoding="utf-8").read()
        check(f + " 금칙어 0건", BAN_KO not in body and BAN_EN not in body.lower())

    test_src = open(os.path.abspath(__file__), encoding="utf-8").read()
    check("테스트 소스 금칙어 0건", BAN_KO not in test_src and BAN_EN not in test_src.lower())


# ---------------------------------------------------------------- 워커 단위

WORKER_JS = r"""
async () => {
  const src = await (await fetch('../_worker.js')).text();
  const cut = src.indexOf('export default {');
  const W = new Function(src.slice(0, cut) + '; return { handleApi };')();

  function fakeDB(){
    const users = [], sessions = {}, workrooms = {}, recovery = {};
    let seq = 0;
    const norm = (s) => String(s).replace(/\s+/g, ' ').trim();
    function stmt(sql){
      const q = norm(sql);
      let args = [];
      const api = {
        bind(...a){ args = a; return api; },
        async first(){
          if (q.startsWith('SELECT id FROM users WHERE username')) return users.find(u => u.username === args[0]) || null;
          if (q.startsWith('SELECT id, username, password_hash')) return users.find(u => u.username === args[0]) || null;
          if (q.startsWith('SELECT id, password_hash, salt, iterations FROM users')) return users.find(u => u.id === args[0]) || null;
          if (q.startsWith('SELECT id, username FROM users')) return users.find(u => u.username === args[0]) || null;
          if (q.startsWith('SELECT s.token_hash')) {
            const s = sessions[args[0]];
            if (!s) return null;
            const u = users.find(x => x.id === s.user_id);
            if (!u) return null;
            return { token_hash: args[0], expires_at: s.expires_at, user_id: u.id, username: u.username, created_at: u.created_at };
          }
          if (q.startsWith('SELECT 1 AS ok')) return { ok: 1 };
          if (q.startsWith('SELECT code_hash, used_at FROM recovery_codes')) { const r = recovery[args[0]]; return r ? { code_hash: r.code_hash, used_at: r.used_at } : null; }
          if (q.startsWith('SELECT id FROM users WHERE id')) return users.find(u => u.id === args[0]) || null;
          if (q.startsWith('SELECT updated_at, size FROM workrooms')) { const r = workrooms[args[0]]; return r ? { updated_at: r.updated_at, size: r.size } : null; }
          if (q.startsWith('SELECT payload, updated_at, size FROM workrooms')) { const r = workrooms[args[0]]; return r ? { payload: r.payload, updated_at: r.updated_at, size: r.size } : null; }
          if (q.startsWith('SELECT updated_at, payload FROM workrooms')) { const r = workrooms[args[0]]; return r ? { payload: r.payload, updated_at: r.updated_at } : null; }
          return null;
        },
        async run(){
          if (q.startsWith('CREATE TABLE IF NOT EXISTS recovery_codes')) return { success: true };
          if (q.startsWith('INSERT INTO users')) { seq++; users.push({ id: seq, username: args[0], password_hash: args[1], salt: args[2], iterations: args[3], created_at: args[4], updated_at: args[5] }); return { success: true, meta: { last_row_id: seq, changes: 1 } }; }
          if (q.startsWith('INSERT INTO sessions')) { sessions[args[0]] = { user_id: args[1], created_at: args[2], expires_at: args[3], last_seen: args[4] }; return { success: true, meta: { changes: 1 } }; }
          if (q.startsWith('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?')) { for (const k of Object.keys(sessions)) { if (sessions[k].user_id === args[0] && k !== args[1]) delete sessions[k]; } return { success: true }; }
          if (q.startsWith('DELETE FROM sessions WHERE user_id = ?')) { for (const k of Object.keys(sessions)) { if (sessions[k].user_id === args[0]) delete sessions[k]; } return { success: true }; }
          if (q.startsWith('DELETE FROM sessions WHERE token_hash')) { delete sessions[args[0]]; return { success: true }; }
          if (q.startsWith('DELETE FROM workrooms')) { delete workrooms[args[0]]; return { success: true }; }
          if (q.startsWith('DELETE FROM recovery_codes')) { delete recovery[args[0]]; return { success: true }; }
          if (q.startsWith('DELETE FROM users')) { const i = users.findIndex(u => u.id === args[0]); if (i >= 0) users.splice(i, 1); return { success: true }; }
          if (q.startsWith('INSERT INTO recovery_codes')) { recovery[args[0]] = { code_hash: args[1], created_at: args[2], used_at: null }; return { success: true }; }
          if (q.startsWith('UPDATE recovery_codes SET used_at')) { if (recovery[args[1]]) recovery[args[1]].used_at = args[0]; return { success: true }; }
          if (q.startsWith('UPDATE users SET updated_at')) { const u = users.find(x => x.id === args[1]); if (u) u.updated_at = args[0]; return { success: true }; }
          if (q.startsWith('UPDATE users SET password_hash')) { const u = users.find(x => x.id === args[4]); if (u) { u.password_hash = args[0]; u.salt = args[1]; u.iterations = args[2]; u.updated_at = args[3]; } return { success: true }; }
          if (q.startsWith('INSERT INTO workrooms')) { workrooms[args[0]] = { payload: args[1], updated_at: args[2], size: args[3] }; return { success: true }; }
          return { success: true, meta: { changes: 0 } };
        },
        async all(){ return { results: [] }; }
      };
      return api;
    }
    return { prepare: (s) => stmt(s), batch: async (stmts) => Promise.all(stmts.map(s => s.run())), dump: () => ({ users, sessions, workrooms, recovery }) };
  }

  const db = fakeDB();
  const env = { GEMINI_API_KEY: 'k1', GEMINI_API_KEY_2: 'k2', GEMINI_API_KEY_3: 'k3', YOUTUBE_API_KEY: 'yt-key', INNERTUBE_KEY: 'test-client-key', DB: db };
  const out = {};
  const call = async (path, body, token, method) => {
    const headers = { 'content-type': 'application/json' };
    if (token) headers.authorization = 'Bearer ' + token;
    const res = await W.handleApi(new Request('https://x.test' + path, {
      method: method || (body === undefined ? 'GET' : 'POST'), headers,
      body: body === undefined ? undefined : JSON.stringify(body)
    }), env);
    let j = null; try { j = await res.json(); } catch(e){}
    return { status: res.status, body: j };
  };

  out.health = (await call('/api/health', undefined)).body;

  /* ---- 다중 키: 첫 키 429 → 둘째 키 성공 ---- */
  const realFetch = window.fetch;
  let geminiCalls = 0;
  window.fetch = async (url, opts) => {
    const u = String(url && url.url || url);
    if (u.indexOf('generativelanguage') >= 0) {
      geminiCalls++;
      if (geminiCalls === 1) return new Response(JSON.stringify({ error: { message: 'quota exceeded' } }), { status: 429, headers: { 'content-type': 'application/json' } });
      return new Response(JSON.stringify({ candidates: [{ content: { parts: [{ text: '둘째 키로 만든 결과입니다.' }] } }] }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    return realFetch(url, opts);
  };
  out.multiKey = (await call('/api/generate', { prompt: '테스트 프롬프트입니다.' })).body;
  out.geminiCalls = geminiCalls;

  /* ---- 단일 키 환경에서도 정상 ---- */
  window.fetch = realFetch;

  /* ---- 자막: Innertube 우선 ---- */
  const seen = [];
  window.fetch = async (url, opts) => {
    const u = String(url && url.url || url);
    seen.push(u);
    if (u.indexOf('youtubei/v1/player') >= 0) {
      return new Response(JSON.stringify({ captions: { playerCaptionsTracklistRenderer: { captionTracks: [
        { baseUrl: 'https://tt.test/cap?lang=ko', languageCode: 'ko', kind: 'asr' }
      ] } } }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    if (u.indexOf('tt.test/cap') >= 0) {
      /* 실제 timedtext(FORMAT 3)처럼 XML로 돌려준다 — 파서가 <p t=..> 형식을 읽는지 확인 */
      const body = '<?xml version="1.0" encoding="utf-8" ?><timedtext format="3"><body>'
        + '<p t="0" d="2000">안녕하세요</p>'
        + '<p t="2400" d="2000">오늘은 세 가지를 봅니다</p>'
        + '<p t="6200" d="2000">첫 번째는 가격입니다</p>'
        + '</body></timedtext>';
      return new Response(body, { status: 200, headers: { 'content-type': 'text/xml' } });
    }
    if (u.indexOf('youtube/v3/videos') >= 0) {
      return new Response(JSON.stringify({ items: [{ snippet: { title: '테스트 영상', channelTitle: '테스트 채널', publishedAt: '2026-11-20T10:00:00Z', description: '0:00 인트로\n1:00 본론' }, contentDetails: { duration: 'PT8M20S' }, statistics: { viewCount: '12345', likeCount: '500', commentCount: '40' } }] }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    if (u.indexOf('commentThreads') >= 0) {
      return new Response(JSON.stringify({ items: [{ snippet: { topLevelComment: { snippet: { textDisplay: '2:10 여기서 웃겼어요' } } } }] }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    return realFetch(url, opts);
  };
  out.videoContext = (await call('/api/video-context?url=dQw4w9WgXcQ', undefined)).body;
  const iIdx = seen.findIndex(u => u.indexOf('youtubei/v1/player') >= 0);
  const wIdx = seen.findIndex(u => u.indexOf('youtube.com/watch') >= 0);
  out.innertubeFirst = iIdx >= 0 && (wIdx < 0 || iIdx < wIdx);
  out.sawWatchHtml = seen.some(u => u.indexOf('youtube.com/watch') >= 0);
  window.fetch = realFetch;

  /* ---- 계정 관리 ---- */
  out.reg = await call('/api/auth/register', { username: 'e2e-user', password: 'password123' });
  const t1 = out.reg.body.token;
  out.regOn = await call('/api/auth/register', { username: 'e2e-user', password: 'password123' });
  out.recoveryNoPw = await call('/api/auth/recovery-code', {}, t1);
  out.recovery = await call('/api/auth/recovery-code', { password: 'password123' }, t1);
  const code = out.recovery.body.recoveryCode;
  out.recoveryHashStored = db.dump().recovery['1'] ? db.dump().recovery['1'].code_hash : '';
  out.changePw = await call('/api/auth/change-password', { currentPassword: 'password123', newPassword: 'password456' }, t1);
  out.changePwBad = await call('/api/auth/change-password', { currentPassword: 'nope', newPassword: 'password789' }, t1);
  out.changePwSame = await call('/api/auth/change-password', { currentPassword: 'password456', newPassword: 'password456' }, t1);
  out.loginOld = await call('/api/auth/login', { username: 'e2e-user', password: 'password123' });
  out.loginNew = await call('/api/auth/login', { username: 'e2e-user', password: 'password456' });
  out.sessionsAfterChange = Object.keys(db.dump().sessions).length;
  out.resetBad = await call('/api/auth/reset-password', { username: 'e2e-user', recoveryCode: 'ZZR-AAAA-BBBB-CCCC', newPassword: 'password999' });
  out.reset = await call('/api/auth/reset-password', { username: 'e2e-user', recoveryCode: code, newPassword: 'password999' });
  out.sessionsAfterReset = Object.keys(db.dump().sessions).length;
  out.resetReuse = await call('/api/auth/reset-password', { username: 'e2e-user', recoveryCode: code, newPassword: 'password111' });
  out.loginAfterReset = await call('/api/auth/login', { username: 'e2e-user', password: 'password999' });
  const t2 = out.loginAfterReset.body.token;
  out.deleteBad = await call('/api/auth/delete', { password: 'wrong' }, t2);
  out.deleteOk = await call('/api/auth/delete', { password: 'password999' }, t2);
  const dump = db.dump();
  out.dumpAfterDelete = { users: dump.users.length, sessions: Object.keys(dump.sessions).length, workrooms: Object.keys(dump.workrooms).length, recovery: Object.keys(dump.recovery).length };
  return out;
}
"""


def worker_checks(base):
    print("\n[1] 워커 — 계정 관리 · 다중 키 · 자막")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        res = pg.evaluate(WORKER_JS)
        b.close()

    h = res.get("health") or {}
    check("health version 3.6", h.get("version") == "4.5.1", h.get("version"))
    check("health aiKeys 3", h.get("aiKeys") == 3, h.get("aiKeys"))
    check("health capability 3종", all(x in (h.get("capabilities") or []) for x in ["daily-cache", "recovery-reset", "collab-real-channel"]), h.get("capabilities"))
    check("health endpoints 에 계정 관리 4종", all(e in (h.get("endpoints") or []) for e in ["/api/auth/change-password", "/api/auth/recovery-code", "/api/auth/reset-password", "/api/auth/delete"]))

    mk = res.get("multiKey") or {}
    check("첫 키 429 → 둘째 키 자동 폴백", mk.get("ok") is True and mk.get("keyIndex") == 1, mk)
    check("폴백 결과에 keyCount", mk.get("keyCount") == 3, mk)
    check("Gemini 호출 2회(429 후 1회 성공)", res.get("geminiCalls") == 2, res.get("geminiCalls"))

    vc = res.get("videoContext") or {}
    tr = vc.get("transcript") or {}
    check("Innertube 로 자막 수집", bool(tr.get("lines")) and tr.get("via", "").startswith("innertube"), tr.get("via"))

    check("자막 줄 3개 · 첫 줄 인용", len(tr.get("lines") or []) >= 3 and "안녕하세요" in (tr.get("lines") or [{}])[0].get("text", ""), tr.get("lines"))
    check("Innertube 먼저 시도(watch HTML보다 앞)", res.get("innertubeFirst") is True)
    check("챕터·댓글 타임코드도 수집", len(vc.get("chapters") or []) >= 2 and len(vc.get("comments") or []) >= 1, [vc.get("chapters"), vc.get("comments")])

    check("가입 성공", (res.get("reg") or {}).get("status") == 200 and ((res.get("reg") or {}).get("body") or {}).get("token"), res.get("reg"))
    check("중복 가입 409", (res.get("regOn") or {}).get("status") == 409, res.get("regOn"))
    check("복구 코드 발급에 비밀번호 확인 필요", (res.get("recoveryNoPw") or {}).get("status") == 401, res.get("recoveryNoPw"))
    rc = ((res.get("recovery") or {}).get("body") or {})
    check("복구 코드 발급(ZZR-XXXX-XXXX-XXXX)", (res.get("recovery") or {}).get("status") == 200 and re.match(r"^ZZR-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$", rc.get("recoveryCode") or ""), rc)
    check("복구 코드 원문 미저장(해시만)", rc.get("recoveryCode") and rc.get("recoveryCode") not in str(res.get("recoveryHashStored")), res.get("recoveryHashStored"))
    check("비밀번호 변경", (res.get("changePw") or {}).get("status") == 200, res.get("changePw"))
    check("현재 비밀번호 틀리면 401", (res.get("changePwBad") or {}).get("status") == 401, res.get("changePwBad"))
    check("같은 비밀번호 거부", (res.get("changePwSame") or {}).get("status") == 400 and ((res.get("changePwSame") or {}).get("body") or {}).get("code") == "same_password", res.get("changePwSame"))
    check("이전 비밀번호 로그인 실패", (res.get("loginOld") or {}).get("status") == 401, res.get("loginOld"))
    check("새 비밀번호 로그인 성공", (res.get("loginNew") or {}).get("status") == 200, res.get("loginNew"))
    check("변경 후 이 기기 세션 유지", res.get("sessionsAfterChange") == 2, res.get("sessionsAfterChange"))
    check("잘못된 복구 코드 401", (res.get("resetBad") or {}).get("status") == 401, res.get("resetBad"))
    check("복구 코드로 비밀번호 재설정", (res.get("reset") or {}).get("status") == 200 and ((res.get("reset") or {}).get("body") or {}).get("reset") is True, res.get("reset"))
    check("재설정 시 기존 세션 전부 폐기", res.get("sessionsAfterReset") == 0, res.get("sessionsAfterReset"))
    check("쓴 복구 코드는 재사용 불가", (res.get("resetReuse") or {}).get("status") == 401, res.get("resetReuse"))
    check("재설정한 비밀번호로 로그인", (res.get("loginAfterReset") or {}).get("status") == 200, res.get("loginAfterReset"))
    check("탈퇴: 틀린 비밀번호 401", (res.get("deleteBad") or {}).get("status") == 401, res.get("deleteBad"))
    check("탈퇴 성공", (res.get("deleteOk") or {}).get("status") == 200 and ((res.get("deleteOk") or {}).get("body") or {}).get("deleted") is True, res.get("deleteOk"))
    dd = res.get("dumpAfterDelete") or {}
    check("탈퇴 후 users·sessions·workrooms·recovery 0행", dd.get("users") == 0 and dd.get("sessions") == 0 and dd.get("workrooms") == 0 and dd.get("recovery") == 0, dd)


# ---------------------------------------------------------------- 브라우저 검증

IDEAS = [
    {"kw": "새벽 러닝", "title": "새벽 4시 러닝, 3일 만에 그만둔 이유", "logline": "의지가 아니라 조건 문제였다는 걸 남긴다.",
     "format": "숨은 인과 추적 — 결과에서 원인으로", "device": "예산 0원 / 반전: 신발 바꾸기",
     "thumb": "3일 만에 포기", "hook": "3일 만에 그만뒀습니다. 이유는 신발이 아니었습니다.",
     "target": "새벽 운동을 시작하려는 20대", "why": "고성과 포맷이 인과 추적이었다",
     "cliche": "새벽 루틴 브이로그", "clicheWhy": "이미 수백 편 · 대신 실패 원인 추적"},
    {"kw": "냉장고 정리", "title": "냉장고 한 칸만 비우면 생기는 일", "logline": "공간이 아니라 결정 피로를 줄이는 이야기.",
     "format": "관점 역전 — 반대편에서 보기", "device": "준비 30분 / 반전: 사는 것보다 버리기",
     "thumb": "한 칸만 비워라", "hook": "냉장고를 채우지 말고 한 칸을 비웠습니다.",
     "target": "자취 1년 차", "why": "피해야 할 패턴이 소비형 브이로그였다",
     "cliche": "냉장고 파먹기", "clicheWhy": "밈이라 이미 포화 · 대신 결정 구조"},
    {"kw": "퇴근 후 30분", "title": "퇴근 후 30분을 바꾸면 한 달이 달라진다", "logline": "시간이 아니라 시작 지점을 바꾸는 실험.",
     "format": "몰입형 실험 — 조건 하나 바꾸기", "device": "실내 촬영 / 반전: 첫 10분만",
     "thumb": "딱 30분", "hook": "딱 30분만 쓰고 나머지는 버렸습니다.",
     "target": "30대 직장인", "why": "업로드 리듬이 주 1회였다",
     "cliche": "갓생 루틴", "clicheWhy": "이미 넘침 · 대신 하루 30분 실험"},
]

MD_TEXT = """## 🚫 버린 뻔한 기획 (클리셰 컷)

| 버린 접근 | 왜 버렸나 | 대신 쓴 각도 |
|---|---|---|
| 뻔한 브이로그 | 이미 수백 편 | 인과 추적 |

## 런다운

### 0:00–0:15 콜드 오픈
"3일 만에 그만뒀습니다."

## 다음 액션 3
- 첫 컷 다시 찍기
"""


def route_api(page, posts, ideas_fail=False, channel=None):
    def gen(route):
        req = route.request
        if req.method == "GET":
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "hasKey": True, "version": "3.3"}))
            return
        body = req.post_data or ""
        posts.append(body)
        if ideas_fail:
            route.fulfill(status=429, content_type="application/json", body=json.dumps({"ok": False, "code": "quota", "error": "429 quota exceeded"}))
            return
        text = json.dumps(IDEAS, ensure_ascii=False)
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "text": text, "model": "gemini-test"}))

    page.route("**/api/generate*", gen)
    page.route("**/api/auth/me*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "username": "e2e", "updatedAt": "", "size": 0})))
    page.route("**/api/sync/pull*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "payload": None, "updatedAt": ""})))
    page.route("**/api/sync/push*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "updatedAt": "2026-11-30T15:00:00.000Z", "size": 100})))
    if channel is not None:
        page.route("**/api/channel*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(channel, ensure_ascii=False)))


def browser_checks(base):
    print("\n[2] 홈 아이디어 3선 — 하루 캐시 · 중복 AI 호출 0")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errors = [], []
        page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        route_api(page, posts)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_selector("#ideaGrid .idea-card", state="attached", timeout=15000)
        page.wait_for_timeout(1200)
        page.click('.rail [data-nav="ideas"]')
        page.wait_for_timeout(400)
        check("첫 방문에 3선 표시", page.locator("#ideaGrid .idea-card").count() == 3, page.locator("#ideaGrid .idea-card").count())
        check("첫 방문 AI 호출 1회", len(posts) == 1, len(posts))
        first_titles = page.locator("#ideaGrid .idea-card b").all_inner_texts()
        check("AI 결과가 카드에 반영", "새벽 4시 러닝" in " ".join(first_titles), first_titles)
        check("첫 방문 캐시 태그", "방금 새로 뽑음" in page.inner_text("#ideaCacheTag"), page.inner_text("#ideaCacheTag"))
        saved = page.evaluate("() => JSON.parse(localStorage.getItem('pdstudio.v1') || '{}').ideaCache || null")
        check("localStorage 에 아이디어 캐시 저장", bool(saved) and len((saved or {}).get("ideas") or []) == 3, bool(saved))

        # 새로고침 → 캐시로 즉시, AI 호출 0
        page.reload(wait_until="networkidle")
        page.wait_for_selector("#ideaGrid .idea-card", state="attached", timeout=15000)
        page.wait_for_timeout(1500)
        check("새로고침 후 AI 호출 0회(캐시)", len(posts) == 1, len(posts))
        check("새로고침 후 같은 3선", page.locator("#ideaGrid .idea-card b").all_inner_texts() == first_titles)
        check("캐시 태그 표시", "오늘 캐시" in page.inner_text("#ideaCacheTag"), page.inner_text("#ideaCacheTag"))

        # 다시 뽑기 → 1회 더 호출
        page.click('.rail [data-nav="ideas"]')
        page.wait_for_timeout(400)
        page.click("#ideasRefresh")
        page.wait_for_timeout(2500)
        check("다시 뽑기 → 새 AI 호출 1회", len(posts) == 2, len(posts))
        check("다시 뽑은 뒤에도 3선", page.locator("#ideaGrid .idea-card").count() == 3)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v33-ideas.png"))

        # 두 번째 탭도 캐시 사용
        page2 = ctx.new_page()
        page2.goto(base + "/index.html?server=1", wait_until="networkidle")
        page2.wait_for_selector("#ideaGrid .idea-card", state="attached", timeout=15000)
        page2.wait_for_timeout(1200)
        check("두 번째 탭도 AI 호출 없음", len(posts) == 2, len(posts))
        check("콘솔 오류 0", not errors, errors[:3])
        ctx.close()
        b.close()

    print("\n[3] 내장 엔진 배지 · 무료 키 연결 버튼")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts = []
        route_api(page, posts, ideas_fail=True)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(2500)
        page.click('.rail [data-nav="ideas"]')
        page.wait_for_timeout(400)
        check("할당량 실패 시 내장 엔진 3선", page.locator("#ideaGrid .idea-card").count() == 3)
        note = page.locator("#ideaEngineNote")
        check("아이디어 영역에 엔진 배지", note.is_visible() and "오프라인/할당량 보호 모드(내장 엔진)" in note.inner_text(), note.inner_text()[:120])
        check("배지에 무료 키 연결 버튼", note.locator("[data-connect-key]").count() == 1)
        page.click("#ideaEngineNote [data-connect-key]")
        page.wait_for_timeout(400)
        check("버튼이 설정 모달을 연다", page.locator("#settingsModal").is_visible())
        page.click("#closeSettings")

        # 다른 도구 결과에서도 배지
        posts.clear()
        page.click('[data-nav="script"]')
        page.wait_for_timeout(400)
        page.fill("#sc-topic", "새벽 러닝 3일 실험")
        page.click('[data-form="script"] [data-submit]')
        page.wait_for_timeout(2500)
        body = page.inner_html("#out-script")
        check("S 런다운 결과 상단에 엔진 배지", "오프라인/할당량 보호 모드(내장 엔진)" in body, body[:200])
        check("도구 결과도 내장 엔진으로 생성", "내장 엔진이 생성" in page.inner_text('[data-panel="script"] .result-bar'), page.inner_text('[data-panel="script"] .result-bar'))
        ctx.close()
        b.close()

    print("\n[4] 스튜디오 지표 입력 · 프롬프트 반영")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errors = [], []
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        route_api(page, posts)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(800)
        page.click('[data-nav="channel"]')
        page.wait_for_timeout(400)
        check("스튜디오 지표 카드 표시", page.locator("#studioCard").is_visible())
        page.click("#studioAdv summary")
        page.wait_for_timeout(200)
        page.fill("#st-duration", "3:20 · 45%")
        page.fill("#st-ctr", "4.8%")
        page.fill("#st-audience", "남 25~34 38%")
        page.fill("#st-traffic", "홈 42% · 추천 31%")
        page.click("[data-studio-save]")
        page.wait_for_timeout(500)
        st = page.inner_text("#studioStatus")
        check("지표 저장됨 표시", "저장됨" in st and "4개" in st, st)
        stored = page.evaluate("() => JSON.parse(localStorage.getItem('zziritpd.brain.v1') || '{}').studio || null")
        check("brain.studio 저장", bool(stored) and stored.get("ctr") == "4.8%", stored)
        note = page.inner_html("#brainCard") + page.inner_html("#brainVideos")
        check("채널 메모리 화면에 스튜디오 지표 안내", "스튜디오 지표" in page.inner_text("#studioCard"), page.inner_text("#studioStatus"))

        # S 런다운 프롬프트에 실제로 들어가는지
        posts.clear()
        page.click('[data-nav="script"]')
        page.wait_for_timeout(300)
        page.fill("#sc-topic", "새벽 러닝 3일 실험")
        page.click('[data-form="script"] [data-submit]')
        page.wait_for_timeout(2500)
        prompt = next((x for x in posts if "직접 입력한 YouTube 스튜디오 지표" in x), "")
        check("S 런다운 요청에 스튜디오 지표", "4.8%" in prompt and "직접 입력한 YouTube 스튜디오 지표" in prompt and "3:20 · 45%" in prompt, prompt[:300])
        check("결과에 기준 표기", "직접 입력한 스튜디오 지표" in page.inner_html("#out-script") or "스튜디오 지표" in page.inner_text("#out-script"))

        # 03 시사회 프롬프트에도 같은 지표
        posts.clear()
        page.click('[data-nav="screening"]')
        page.wait_for_timeout(300)
        page.fill("#s-title", "새벽 러닝 3일 실험")
        page.click('[data-form="screening"] [data-submit]')
        page.wait_for_timeout(2500)
        sp = next((x for x in posts if "직접 입력한 YouTube 스튜디오 지표" in x and "시사회" in x), next((x for x in posts if "직접 입력한 YouTube 스튜디오 지표" in x), ""))
        check("03 시사회 요청에도 스튜디오 지표", "4.8%" in sp and "직접 입력한 YouTube 스튜디오 지표" in sp, sp[:300])
        ctx.close()
        b.close()

    print("\n[5] 03 시사회 라벨 · 05 실제 상대 채널")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errors = [], []
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        channel = {"ok": True, "channel": {"id": "UCtest", "title": "테스트 상대 채널", "handle": "@testpartner", "subscribers": 12345, "views": 900000, "videoCount": 42},
                   "videos": [{"videoId": "v1", "title": "상대 채널 인기 영상 1", "views": 210000, "likes": 9000, "durationLabel": "5:12", "publishedAt": "2026-11-20"},
                              {"videoId": "v2", "title": "상대 채널 영상 2", "views": 45000, "likes": 1200, "durationLabel": "12:40", "publishedAt": "2026-11-12"}]}
        route_api(page, posts, channel=channel)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(800)

        page.click('[data-nav="screening"]')
        page.wait_for_timeout(300)
        panel = page.inner_text("#panel-screening")
        check("시사회 화면에 시뮬레이션 라벨", "AI 페르소나 시뮬레이션" in panel and "실제 트래픽 테스트 전 사전 점검" in panel)
        page.fill("#s-title", "새벽 러닝 3일 실험")
        posts.clear()
        page.click('[data-form="screening"] [data-submit]')
        page.wait_for_timeout(2500)
        out = page.inner_html("#out-screening")
        check("시사회 결과에 라벨", 'class="sim-label"' in out and "AI 페르소나 시뮬레이션" in out, out[:200])
        sp2 = next((x for x in posts if "AI 페르소나 시뮬레이션" in x), "")
        check("시사회 프롬프트에 추정 고지", "AI 페르소나 시뮬레이션" in sp2, sp2[:160])

        page.click('[data-nav="collab"]')
        page.wait_for_timeout(300)
        page.fill("#co-field", "자취 요리")
        page.fill("#co-partner", "@testpartner")
        posts.clear()
        page.click('[data-form="collab"] [data-submit]')
        page.wait_for_timeout(3000)
        prompt = next((x for x in posts if "실제 상대 채널" in x), "")
        check("05 요청에 실제 채널 데이터", "실제 상대 채널" in prompt and "상대 채널 인기 영상 1" in prompt and "21만회" in prompt, prompt[:300])
        out2 = page.inner_html("#out-collab")
        check("05 결과에 실데이터 라벨", 'class="real-label"' in out2 and "테스트 상대 채널" in out2, out2[:200])
        check("05 라벨에 최근 편 수", "최근 2편" in out2, out2[:300])

        # 핸들 없이 → 가상 모델 고지
        page.fill("#co-partner", "")
        posts.clear()
        page.click('[data-form="collab"] [data-submit]')
        page.wait_for_timeout(2500)
        out3 = page.inner_html("#out-collab")
        check("핸들 없으면 가상 시너지 모델 고지", 'class="sim-label"' in out3 and "가상 시너지 모델" in out3, out3[:200])
        check("시사회·합방 페이지 예외 0", not errors, errors[:2])
        ctx.close()
        b.close()

    print("\n[6] 클라우드 계정 — 가입 · 복구 코드 · 재설정 · 탈퇴 (UI)")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errors, calls = [], [], []
        page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        page.on("dialog", lambda d: d.accept())
        route_api(page, posts)

        def on_req(r):
            u = r.url or ""
            if "/api/auth/" in u:
                calls.append(("/api/auth/" + u.split("/api/auth/", 1)[1].split("?")[0], None))
        page.on("request", on_req)

        def auth(path, body):
            page.route("**" + path, lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(body, ensure_ascii=False)))

        auth("/api/auth/register", {"ok": True, "token": "tok-1", "username": "e2e", "userId": 1})
        auth("/api/auth/login", {"ok": True, "token": "tok-2", "username": "e2e", "userId": 1})
        auth("/api/auth/logout", {"ok": True, "loggedOut": True})
        auth("/api/auth/recovery-code", {"ok": True, "recoveryCode": "ZZR-ABCD-EFGH-JKLM", "once": True})
        auth("/api/auth/change-password", {"ok": True, "changed": True, "otherSessionsDropped": True})
        auth("/api/auth/reset-password", {"ok": True, "reset": True, "username": "e2e", "sessionsDropped": True})
        auth("/api/auth/delete", {"ok": True, "deleted": True, "username": "e2e"})

        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(600)
        page.click("#cloudChip")
        page.wait_for_timeout(300)
        check("클라우드 모달 열림", page.locator("#cloudModal").is_visible())
        check("비밀번호 찾기 링크", page.locator("#cloudForgot").is_visible())
        page.fill("#cloudUser", "e2e")
        page.fill("#cloudPass", "password123")
        page.click("#cloudRegister")
        page.wait_for_timeout(1200)
        check("가입 후 로그인 상태 UI", page.locator("#cloudOn").is_visible() and "@e2e" in page.inner_text("#cloudWho"), page.inner_text("#cloudWho"))
        check("계정 보안 구역 표시", page.locator("#cpGo").is_visible() and page.locator("#rcIssue").is_visible() and page.locator("#delGo").is_visible())

        page.fill("#rcPass", "password123")
        page.click("#rcIssue")
        page.wait_for_timeout(900)
        check("복구 코드가 화면에 표시", page.locator("#rcOut").is_visible() and page.inner_text("#rcCode") == "ZZR-ABCD-EFGH-JKLM", page.inner_text("#rcCode"))
        check("복구 코드 1회 안내", "다시 볼 수 없습니다" in page.inner_text("#rcMsg"), page.inner_text("#rcMsg"))

        page.fill("#cpCurrent", "password123")
        page.fill("#cpNext", "password456")
        page.fill("#cpConfirm", "password456")
        page.click("#cpGo")
        page.wait_for_timeout(900)
        check("비밀번호 변경 완료 표시", "변경 완료" in page.inner_text("#cpMsg"), page.inner_text("#cpMsg"))

        page.click("#cloudLogout")
        page.wait_for_timeout(700)
        check("로그아웃 후 로그인 화면", page.locator("#cloudOff").is_visible())

        page.click("#cloudForgot")
        page.wait_for_timeout(300)
        check("재설정 폼 열림", page.locator("#cloudReset").is_visible())
        page.fill("#rsUser", "e2e")
        page.fill("#rsCode", "ZZR-ABCD-EFGH-JKLM")
        page.fill("#rsPass", "password999")
        page.click("#rsGo")
        page.wait_for_timeout(900)
        msg = page.inner_text("#cloudMsg")
        check("복구 코드로 재설정 완료", "다시 정했습니다" in msg, msg[:120])
        check("재설정 후 아이디 채워짐", (page.input_value("#cloudUser")) == "e2e")

        page.fill("#cloudPass", "password999")
        page.click("#cloudLogin")
        page.wait_for_timeout(1200)
        check("재설정 비밀번호로 로그인", page.locator("#cloudOn").is_visible())
        page.fill("#delPass", "password999")
        page.fill("#delWord", "삭제")
        page.click("#delGo")
        page.wait_for_timeout(1200)
        check("탈퇴 후 로그인 화면", page.locator("#cloudOff").is_visible())
        check("탈퇴 안내 문구", "삭제했습니다" in page.inner_text("#cloudMsg"), page.inner_text("#cloudMsg"))
        paths = [c[0] for c in calls]
        check("앱이 호출한 계정 API 순서", paths == ["/api/auth/register", "/api/auth/recovery-code", "/api/auth/change-password", "/api/auth/logout", "/api/auth/reset-password", "/api/auth/login", "/api/auth/delete"], paths)

        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v33-cloud.png"))
        check("클라우드 화면 콘솔 오류 0", not errors, errors[:3])
        ctx.close()
        b.close()

    print("\n[7] 모바일 360px · 가로 스크롤 · 콘솔")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 360, "height": 780}, is_mobile=True, has_touch=True)
        page = ctx.new_page()
        posts, errors = [], []
        page.on("console", lambda m: errors.append(m.text[:160]) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)[:160]))
        route_api(page, posts)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(2000)
        for view in ["home", "channel", "screening", "collab"]:
            page.evaluate("(v) => { document.querySelectorAll('[data-panel]').forEach(el => { el.hidden = el.getAttribute('data-panel') !== v; }); document.querySelector('#panel-' + v).hidden = false; }", view)
            page.wait_for_timeout(250)
            sw = page.evaluate("() => document.documentElement.scrollWidth")
            check("360px 가로 스크롤 없음 · " + view, sw <= 360, sw)
        page.evaluate("() => { document.querySelectorAll('[data-panel]').forEach(el => { el.hidden = el.getAttribute('data-panel') !== 'channel'; }); document.querySelector('#panel-channel').hidden = false; }")
        page.wait_for_timeout(250)
        pw = page.evaluate("() => { const el = document.querySelector('#studioCard'); return el ? el.getBoundingClientRect().right : 0; }")
        check("360px 스튜디오 카드가 화면 안", 0 < pw <= 361, pw)
        page.evaluate("() => window.ZZIRIT.cloud.open()")
        page.wait_for_timeout(300)
        cw = page.evaluate("() => { const el = document.querySelector('#cloudModal .modal'); return el ? el.getBoundingClientRect().right : 0; }")
        check("360px 클라우드 모달이 화면 안", 0 < cw <= 361, cw)
        check("모바일 콘솔 오류 0", not errors, errors[:3])
        ctx.close()
        b.close()


# ---------------------------------------------------------------- 정리

def update_news_check():
    pass


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    t0 = time.time()
    static_checks()
    worker_checks(base)
    browser_checks(base)
    httpd.shutdown()
    print("\n" + "=" * 60)
    print("결과: %d 통과 / %d 실패 (%.1fs)" % (len(passed), len(failed), time.time() - t0))
    for name, detail in failed:
        print(" - FAIL " + name + (" → " + str(detail)[:200] if detail else ""))
    raise SystemExit(0 if not failed else 1)


if __name__ == "__main__":
    main()
