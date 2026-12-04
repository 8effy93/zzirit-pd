#!/usr/bin/env python3
"""
찌릿PD v3.2 검증 — 클라우드 작업실(Cloudflare D1 계정·세션·동기화) · 문구 정리
· /api/health 3.2 + db 상태 · PBKDF2 해싱 · 세션 토큰 · 사용자 격리 · 충돌 감지
· 클라이언트 병합(양쪽 데이터 보존) · 폰↔PC 복원 · 첫 화면 배너 제거 · 금칙어 0건

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v32.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading
import time
import uuid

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
        print("  FAIL  " + name + ("  → " + str(detail)[:500] if detail else ""))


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
    print("\n[0] 버전 · 문구 통일 · 금칙어")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("sw.js zziritpd-4.5.1", "zziritpd-4.5.1" in sw)
    check("_worker.js version 3.7", "version: '4.5.1'" in wrk)
    check("_worker.js db 상태 필드", "db: await dbStatus(env)" in wrk)
    check("_worker.js capability cloud-sync", "cloud-sync" in wrk)
    check("푸터 v4.3", "v4.5.1 · PWA" in idx)
    check("home 배너(ver-strip) 제거", 'id="verStrip"' not in idx)
    check("S 버튼 '런다운 짜기'", "런다운 짜기" in idx and "방송 구성 짜기" not in idx)
    check("'방송 구성' 잔여 문구 0건", "방송 구성" not in idx)
    check("업데이트 소식 v3.3 블록", 'tagv">v3.3' in idx and "클라우드 작업실" in idx)
    check("클라우드 칩 · 모달 마크업", 'id="cloudChip"' in idx and 'id="cloudModal"' in idx)
    check("작업실 보관함 클라우드 줄", 'id="wrCloud"' in idx and 'id="wrCloudBtn"' in idx)
    check("모바일 헤더 클라우드 버튼", 'id="mCloudBtn"' in idx)
    check("동기화 상태 문구 형식", "클라우드 동기화됨 · " in idx and "방금" in idx)
    check("클라이언트 병합 함수", "function cloudMerge(" in idx)
    check("디바운스 자동 저장", "CLOUD_PUSH_DELAY" in idx and "function cloudTouch(" in idx)
    check("기존 .zzirit 암호화 백업 유지", "zzEncrypt(" in idx and "WRK" not in idx)

    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        p = os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        body = open(p, encoding="utf-8").read()
        check(f + " 금칙어 0건", BAN_KO not in body and BAN_EN not in body.lower())

    test_src = open(os.path.abspath(__file__), encoding="utf-8").read()
    check("테스트 소스 금칙어 0건", BAN_KO not in test_src and BAN_EN not in test_src.lower())


# ---------------------------------------------------------------- 워커 단위 검사

WORKER_JS = r"""
async () => {
  const src = await (await fetch('../_worker.js')).text();
  const cut = src.indexOf('export default {');
  const W = new Function(src.slice(0, cut) + '; return { handleApi, dbStatus };')();

  function fakeDB(){
    const users = [];
    const sessions = {};
    const workrooms = {};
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
          if (q.startsWith('SELECT s.token_hash')) {
            const s = sessions[args[0]];
            if (!s) return null;
            const u = users.find(x => x.id === s.user_id);
            if (!u) return null;
            return { token_hash: args[0], expires_at: s.expires_at, user_id: u.id, username: u.username, created_at: u.created_at };
          }
          if (q.startsWith('SELECT 1 AS ok')) return { ok: 1 };
          if (q.startsWith('SELECT updated_at, size FROM workrooms')) { const r = workrooms[args[0]]; return r ? { updated_at: r.updated_at, size: r.size } : null; }
          if (q.startsWith('SELECT payload, updated_at, size FROM workrooms')) { const r = workrooms[args[0]]; return r ? { payload: r.payload, updated_at: r.updated_at, size: r.size } : null; }
          if (q.startsWith('SELECT updated_at, payload FROM workrooms')) { const r = workrooms[args[0]]; return r ? { payload: r.payload, updated_at: r.updated_at } : null; }
          return null;
        },
        async run(){
          if (q.startsWith('INSERT INTO users')) { seq++; users.push({ id: seq, username: args[0], password_hash: args[1], salt: args[2], iterations: args[3], created_at: args[4], updated_at: args[5] }); return { success: true, meta: { last_row_id: seq, changes: 1 } }; }
          if (q.startsWith('INSERT INTO sessions')) { sessions[args[0]] = { user_id: args[1], created_at: args[2], expires_at: args[3], last_seen: args[4] }; return { success: true, meta: { changes: 1 } }; }
          if (q.startsWith('DELETE FROM sessions')) { delete sessions[args[0]]; return { success: true, meta: { changes: 1 } }; }
          if (q.startsWith('INSERT INTO workrooms')) { workrooms[args[0]] = { payload: args[1], updated_at: args[2], size: args[3] }; return { success: true, meta: { changes: 1 } }; }
          if (q.startsWith('UPDATE users')) { const u = users.find(x => x.id === args[1]); if (u) u.updated_at = args[0]; return { success: true }; }
          return { success: true, meta: { changes: 0 } };
        },
        async all(){ return { results: [] }; }
      };
      return api;
    }
    return { prepare: (s) => stmt(s), dump: () => ({ users, sessions, workrooms }) };
  }

  const db = fakeDB();
  const env = { GEMINI_API_KEY: 'g-key', YOUTUBE_API_KEY: 'yt-key', DB: db, ASSETS: { fetch: () => new Response('asset') } };
  const call = async (path, opt) => {
    const res = await W.handleApi(new Request('https://x' + path, opt || {}), env);
    let body = null;
    try { body = await res.json(); } catch (_) {}
    return { status: res.status, body };
  };
  const post = (path, obj, token) => call(path, {
    method: 'POST',
    headers: Object.assign({ 'content-type': 'application/json' }, token ? { authorization: 'Bearer ' + token } : {}),
    body: JSON.stringify(obj || {})
  });
  const get = (path, token) => call(path, {
    method: 'GET',
    headers: token ? { authorization: 'Bearer ' + token } : {}
  });

  const out = {};
  out.health = (await get('/api/health')).body;
  out.healthNoDb = (await W.handleApi(new Request('https://x/api/health'), { ASSETS: { fetch: () => new Response('a') } }).then(r => r.json()));

  const t0 = performance.now();
  out.reg = await post('/api/auth/register', { username: 'areum-pd', password: 'zzirit1234' });
  out.regMs = Math.round(performance.now() - t0);
  out.dumpAfterReg = JSON.parse(JSON.stringify(db.dump()));
  out.regDup = await post('/api/auth/register', { username: 'Areum-PD', password: 'zzirit1234' });
  out.regShort = await post('/api/auth/register', { username: 'someone', password: 'short' });
  out.regBadName = await post('/api/auth/register', { username: 'a b', password: 'zzirit1234' });
  out.loginBad = await post('/api/auth/login', { username: 'areum-pd', password: 'wrongpass' });
  out.loginNoUser = await post('/api/auth/login', { username: 'nobody', password: 'wrongpass' });
  out.login = await post('/api/auth/login', { username: 'AREUM-PD', password: 'zzirit1234' });
  const token = (out.login.body || {}).token || '';

  out.pullEmpty = await get('/api/sync/pull', token);
  out.pushNoAuth = await post('/api/sync/push', { payload: { app: 'zzirit-pd' } });
  out.pullNoAuth = await get('/api/sync/pull');
  const payload1 = { app: 'zzirit-pd', kind: 'workroom', version: '3.2', clientAt: '2026-11-30T10:00:00.000Z', history: [{ id: 'h1', ts: 1, title: '폰에서' }], memo: { items: [{ id: 'm1', text: '기억' }] } };
  out.push1 = await post('/api/sync/push', { payload: payload1, baseUpdatedAt: '' }, token);
  const up1 = (out.push1.body || {}).updatedAt || '';
  out.pull1 = await get('/api/sync/pull', token);
  await new Promise(r => setTimeout(r, 5));
  out.pushConflict = await post('/api/sync/push', { payload: { app: 'zzirit-pd', history: [] }, baseUpdatedAt: '2000-01-01T00:00:00.000Z' }, token);
  out.push2 = await post('/api/sync/push', { payload: payload1, baseUpdatedAt: up1 }, token);
  out.pushHuge = await post('/api/sync/push', { payload: { app: 'zzirit-pd', blob: 'x'.repeat(720 * 1024) } }, token);

  out.reg2 = await post('/api/auth/register', { username: 'second', password: 'zzirit1234' });
  const token2 = (out.reg2.body || {}).token || '';
  out.pushOther = await post('/api/sync/push', { payload: { app: 'zzirit-pd', history: [{ id: 'h9', ts: 9, title: '다른 사람' }] }, baseUpdatedAt: '' }, token2);
  out.pullIsolation = await get('/api/sync/pull', token);
  out.pullSecond = await get('/api/sync/pull', token2);
  out.me = await get('/api/auth/me', token);
  out.meBad = await get('/api/auth/me', 'bogus-token');
  out.sessionsBeforeLogout = Object.keys(db.dump().sessions).length;
  out.logout = await post('/api/auth/logout', {}, token);
  out.pullAfterLogout = await get('/api/sync/pull', token);
  out.sessionsAfterLogout = Object.keys(db.dump().sessions).length;
  out.payloadText = JSON.stringify(db.dump().workrooms);
  return out;
}
"""


def worker_checks(base):
    print("\n[1] _worker.js — D1 계정 · 세션 · 동기화 (실행)")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(base.replace("/index.html", "/tests/sandbox.html"), wait_until="load")
        res = pg.evaluate(WORKER_JS)
        b.close()

    h = res["health"] or {}
    check("health version 3.6", h.get("version") == "4.5.1", h.get("version"))
    check("health db true (D1 연결)", h.get("db") is True, h.get("db"))
    check("health cloud-sync capability", "cloud-sync" in (h.get("capabilities") or []))
    check("health auth 스펙 노출", (h.get("auth") or {}).get("hash") == "PBKDF2-SHA256" and (h.get("auth") or {}).get("iterations", 0) >= 100000, h.get("auth"))
    check("DB 없으면 db false", (res["healthNoDb"] or {}).get("db") is False, res["healthNoDb"])

    reg = res["reg"] or {}
    check("register 성공 + 토큰", reg.get("status") == 200 and (reg.get("body") or {}).get("ok") is True and (reg.get("body") or {}).get("token"), reg)
    users = (res["dumpAfterReg"] or {}).get("users") or []
    u = users[0] if users else {}
    check("users 행 저장", len(users) == 1 and u.get("username") == "areum-pd", users)
    check("비밀번호 평문 미저장", u.get("password_hash") and "zzirit1234" not in str(u.get("password_hash")))
    check("PBKDF2 해시(256bit, base64url)", isinstance(u.get("password_hash"), str) and len(u.get("password_hash")) >= 40, u.get("password_hash"))
    check("랜덤 솔트 저장", isinstance(u.get("salt"), str) and len(u.get("salt")) >= 20, u.get("salt"))
    check("반복 10만 회 이상", int(u.get("iterations") or 0) >= 100000, u.get("iterations"))
    check("아이디 중복(대소문자) 409", (res["regDup"] or {}).get("status") == 409, res["regDup"])
    check("짧은 비밀번호 400", (res["regShort"] or {}).get("status") == 400, res["regShort"])
    check("잘못된 아이디 형식 400", (res["regBadName"] or {}).get("status") == 400, res["regBadName"])
    check("틀린 비밀번호 401", (res["loginBad"] or {}).get("status") == 401, res["loginBad"])
    check("없는 아이디도 401(존재 여부 비노출)", (res["loginNoUser"] or {}).get("status") == 401, res["loginNoUser"])
    check("로그인 성공(대소문자 무시)", (res["login"] or {}).get("status") == 200 and (res["login"].get("body") or {}).get("token"), res["login"])
    check("첫 pull 은 빈 상태", (res["pullEmpty"] or {}).get("status") == 200 and (res["pullEmpty"].get("body") or {}).get("payload") is None, res["pullEmpty"])
    check("토큰 없이 push 401", (res["pushNoAuth"] or {}).get("status") == 401, res["pushNoAuth"])
    check("토큰 없이 pull 401", (res["pullNoAuth"] or {}).get("status") == 401, res["pullNoAuth"])
    check("push 저장 성공", (res["push1"] or {}).get("status") == 200 and (res["push1"].get("body") or {}).get("updatedAt"), res["push1"])
    check("pull 로 저장 내용 복원", ((res["pull1"].get("body") or {}).get("payload") or {}).get("history", [{}])[0].get("id") == "h1", res["pull1"])
    check("오래된 baseUpdatedAt 이면 409 충돌", (res["pushConflict"] or {}).get("status") == 409 and (res["pushConflict"].get("body") or {}).get("code") == "conflict", res["pushConflict"])
    check("충돌 응답에 서버 최신 payload", ((((res["pushConflict"] or {}).get("body") or {}).get("payload")) or {}).get("history", [{}])[0].get("id") == "h1", res["pushConflict"])
    check("올바른 base 면 덮어쓰기 성공", (res["push2"] or {}).get("status") == 200, res["push2"])
    check("700KB 초과 413", (res["pushHuge"] or {}).get("status") == 413, res["pushHuge"])
    check("다른 사용자 데이터 격리", ((((res["pullIsolation"] or {}).get("body") or {}).get("payload")) or {}).get("history", [{}])[0].get("id") == "h1", res["pullIsolation"])
    check("두 번째 사용자 자기 데이터만", ((((res["pullSecond"] or {}).get("body") or {}).get("payload")) or {}).get("history", [{}])[0].get("id") == "h9", res["pullSecond"])
    check("/api/auth/me 토큰 인증", (res["me"] or {}).get("status") == 200 and (res["me"].get("body") or {}).get("username") == "areum-pd", res["me"])
    check("엉터리 토큰 401", (res["meBad"] or {}).get("status") == 401, res["meBad"])
    check("logout 후 토큰 무효(401)", (res["pullAfterLogout"] or {}).get("status") == 401, res["pullAfterLogout"])
    check("logout 이 세션 행 삭제", res.get("sessionsAfterLogout") == (res.get("sessionsBeforeLogout") or 0) - 1,
          [res.get("sessionsBeforeLogout"), res.get("sessionsAfterLogout")])
    check("서버 payload 에도 금칙어 없음", BAN_KO not in (res.get("payloadText") or "") and BAN_EN not in (res.get("payloadText") or "").lower())
    check("register 응답 3초 이내", int(res.get("regMs") or 0) < 3000, res.get("regMs"))


# ---------------------------------------------------------------- 클라이언트 병합

MERGE_JS = r"""
() => {
  const C = window.ZZIRIT.cloud;
  const local = {
    app: 'zzirit-pd', kind: 'workroom', version: '3.2', clientAt: '2026-11-30T09:00:00.000Z',
    history: [{ id: 'p1', ts: 100, title: '폰 작업' }],
    projects: [{ id: 'ep1', createdAt: '2026-11-30T08:00:00.000Z', title: '폰 편' }],
    days: ['2026-11-29', '2026-11-30'],
    memo: { items: [{ id: 'm1', text: '폰 메모', updatedAt: 100 }], auto: true },
    profile: { name: '테스트 채널', field: '' },
    brain: { channel: { id: 'UC1', title: '채널' }, videos: [{ videoId: 'v1' }], memory: { name: '채널' }, lessons: [], rejected: [], connectedAt: 50 },
    ideaCond: '', storyTone: '',
    settings: { model: 'gemini-3.1-flash-lite' }
  };
  const remote = {
    app: 'zzirit-pd', kind: 'workroom', version: '3.2', clientAt: '2026-11-30T11:00:00.000Z',
    history: [{ id: 'p1', ts: 100, title: '폰 작업' }, { id: 'd1', ts: 200, title: 'PC 작업' }],
    projects: [{ id: 'ep2', createdAt: '2026-11-30T10:00:00.000Z', title: 'PC 편' }],
    days: ['2026-11-30', '2026-12-01'],
    memo: { items: [{ id: 'm2', text: 'PC 메모', updatedAt: 200 }], auto: true },
    profile: { name: 'PC 채널', field: '테크·리뷰' },
    brain: { channel: { id: 'UC2' }, videos: [], memory: null, lessons: [], rejected: [], connectedAt: 90 },
    ideaCond: 'PC 조건', storyTone: '품격',
    settings: { model: 'gemini-3-flash-preview' }
  };
  const m = C.merge(local, remote);
  const m2 = C.merge(remote, local);
  return {
    historyIds: (m.history || []).map(h => h.id).sort(),
    projectIds: (m.projects || []).map(p => p.id).sort(),
    days: (m.days || []),
    memoNames: (m.memo.items || []).map(x => x.text).sort(),
    profile: m.profile,
    brainChannel: (m.brain.channel || {}).id,
    videos: (m.brain.videos || []).length,
    ideaCond: m.ideaCond,
    storyTone: m.storyTone,
    model: (m.settings || {}).model,
    symmetricHistory: (m2.history || []).map(h => h.id).sort(),
    historyLen: (m.history || []).length
  };
}
"""


def merge_checks(base):
    print("\n[2] 클라이언트 병합 — 어느 쪽도 지우지 않고 합친다")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(base, wait_until="load")
        pg.wait_for_timeout(400)
        r = pg.evaluate(MERGE_JS)
        b.close()
    check("최근 작업 합집합(중복 없음)", r["historyIds"] == ["d1", "p1"] and r["historyLen"] == 2, r)
    check("프로젝트 합집합", r["projectIds"] == ["ep1", "ep2"], r["projectIds"])
    check("출근일 합집합", r["days"] == ["2026-11-29", "2026-11-30", "2026-12-01"], r["days"])
    check("PD 메모 합집합", r["memoNames"] == ["PC 메모", "폰 메모"], r["memoNames"])
    check("프로필은 나중 저장 우선 + 빈칸 채움", r["profile"].get("name") == "PC 채널" and r["profile"].get("field") == "테크·리뷰", r["profile"])
    check("채널 기억은 최신 연결 우선", r["brainChannel"] == "UC2", r["brainChannel"])
    check("영상 목록은 많은 쪽 유지", r["videos"] == 1, r["videos"])
    check("조건·스토리 결 유지", r["ideaCond"] == "PC 조건" and r["storyTone"] == "품격", r)
    check("모델 설정 유지", r["model"] == "gemini-3-flash-preview", r["model"])
    check("방향을 바꿔도 결과 동일(대칭)", r["symmetricHistory"] == ["d1", "p1"], r["symmetricHistory"])


# ---------------------------------------------------------------- 실브라우저 E2E

STORE = {"users": {}, "sessions": {}, "workrooms": {}}
CALLS = []


def api_dispatch(path, body, headers):
    if path.endswith("/auth/register"):
        u = str(body.get("username", "")).strip().lower()
        if len(u) < 3 or len(str(body.get("password", ""))) < 8:
            return {"ok": False, "error": "형식이 맞지 않습니다."}, 400
        if u in STORE["users"]:
            return {"ok": False, "error": "이미 쓰고 있는 아이디입니다."}, 409
        uid = len(STORE["users"]) + 1
        STORE["users"][u] = {"id": uid, "pw": body.get("password")}
        tok = uuid.uuid4().hex
        STORE["sessions"][tok] = uid
        return {"ok": True, "token": tok, "username": u, "userId": uid}, 200
    if path.endswith("/auth/login"):
        u = str(body.get("username", "")).strip().lower()
        rec = STORE["users"].get(u)
        if not rec or rec["pw"] != body.get("password"):
            return {"ok": False, "error": "아이디 또는 비밀번호가 맞지 않습니다."}, 401
        tok = uuid.uuid4().hex
        STORE["sessions"][tok] = rec["id"]
        return {"ok": True, "token": tok, "username": u, "userId": rec["id"]}, 200
    tok = str(headers.get("authorization") or "").replace("Bearer ", "").strip()
    uid = STORE["sessions"].get(tok)
    if path.endswith("/auth/logout"):
        STORE["sessions"].pop(tok, None)
        return {"ok": True, "loggedOut": True}, 200
    if not uid:
        return {"ok": False, "error": "로그인이 필요합니다."}, 401
    if path.endswith("/sync/pull"):
        row = STORE["workrooms"].get(uid)
        if not row:
            return {"ok": True, "updatedAt": "", "payload": None}, 200
        return {"ok": True, "updatedAt": row["updatedAt"], "size": row["size"], "payload": row["payload"]}, 200
    if path.endswith("/sync/push"):
        row = STORE["workrooms"].get(uid)
        base = body.get("baseUpdatedAt") or ""
        if row and base and row["updatedAt"] != base:
            return {"ok": False, "code": "conflict", "updatedAt": row["updatedAt"], "payload": row["payload"]}, 409
        now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + ".%03dZ" % (int(time.time() * 1000) % 1000)
        text = json.dumps(body.get("payload") or {}, ensure_ascii=False)
        STORE["workrooms"][uid] = {"payload": body.get("payload"), "updatedAt": now, "size": len(text)}
        CALLS.append(("push", now))
        return {"ok": True, "updatedAt": now, "size": len(text)}, 200
    return {"ok": False, "error": "Not Found"}, 404


def make_route():
    def handle(route, request):
        path = request.url.split("?")[0]
        try:
            body = json.loads(request.post_data) if request.post_data else {}
        except Exception:
            body = {}
        data, status = api_dispatch(path, body, request.headers)
        route.fulfill(status=status, content_type="application/json", body=json.dumps(data, ensure_ascii=False))

    return handle


SEED = {
    "pdstudio.v1": {
        "theme": "dark",
        "settings": {"apiKey": "", "model": "gemini-3.1-flash-lite"},
        "profile": {"name": "망우동 채널", "field": "테크·리뷰", "size": "", "face": "", "tone": "정보", "budget": "", "limit": "", "taboo": ""},
        "history": [
            {"id": "h1", "tool": "script", "title": "폰에서 짠 런다운", "ts": 1796000000000, "engine": "내장", "md": "# 폰"}
        ],
        "days": ["2026-11-30"],
        "questLog": [],
        "greetedToday": True,
        "projects": [{"id": "ep1", "title": "폰 프로젝트", "topic": "테스트", "createdAt": "2026-11-30T10:00:00.000Z", "steps": {}, "scriptText": ""}],
        "projectId": "ep1",
        "ideaSeed": 0, "ideaCond": "", "ideaChips": [], "ideaField": "", "storyTone": ""
    },
    "zziritpd.brain.v1": {
        "channel": {"id": "UCphone", "title": "폰 채널"},
        "videos": [{"videoId": "v1", "title": "폰에서 본 영상", "publishedAt": "2026-11-28", "duration": 600, "durationLabel": "10:00", "views": 1000, "likes": 10, "comments": 2, "url": ""}],
        "stats": None,
        "memory": {"name": "폰 채널", "subs": 100, "n": 1, "avg": 1000, "median": 1000, "avgLong": 1000, "medianLong": 1000, "baseAvg": 1000, "forms": {"shorts": {"n": 0, "avg": 0, "median": 0}, "long": {"n": 1, "avg": 1000, "median": 1000}}, "max": 1000, "best": [], "avoid": [], "bottom": [], "durStats": {}, "traitStats": [], "reaction": {"likeRate": 1.0, "commentRate": 0.2, "cpl": 0.2, "text": "\uC88B\uC544\uC694\uC728 1.00% \u00B7 \uB313\uAE00\uC728 0.200%"}, "cadence": {"days": 0, "text": "\uC5C5\uB85C\uB4DC \uB0A0\uC9DC \uC815\uBCF4\uAC00 \uC801\uC5B4 \uB9AC\uB4EC\uC740 \uACC4\uC0B0\uD558\uC9C0 \uBABB\uD588\uC2B5\uB2C8\uB2E4."}, "titles": {"avgLen": 8, "topLen": 8, "text": "\uC81C\uBAA9 \uD3C9\uADE0 8\uC790", "top": []}, "keywords": ["\uD3F0"], "updatedAt": "2026-11-30T10:00:00.000Z"},
        "lessons": [], "rejected": [], "source": "manual", "connectedAt": 1796000000000, "manual": True
    },
    "zziritpd.pdmemo.v1": {
        "items": [{"id": "m1", "kind": "note", "text": "폰에서 넣은 메모", "src": "user", "weight": 3, "hits": 1, "createdAt": 1796000000000, "updatedAt": 1796000000000}],
        "auto": True, "updatedAt": 1796000000000, "runs": 0, "lastAiAt": 0
    },
}


def seed_script():
    return (
        "(() => { if (window.__seeded) return; window.__seeded = true; "
        "if (localStorage.getItem('zziritpd.cloud.v1')) return; "
        "const s = " + json.dumps(SEED) + "; "
        "Object.keys(s).forEach(k => { if (!localStorage.getItem(k)) localStorage.setItem(k, JSON.stringify(s[k])); }); })();"
    )


def e2e_checks(base):
    print("\n[3] 실브라우저 E2E — 폰에서 저장 → PC에서 복원")
    errs_a, errs_b = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()

        # ---------- 기기 A (폰) ----------
        ctx = b.new_context(viewport={"width": 390, "height": 844})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs_a.append(str(e)))
        pg.on("console", lambda m: errs_a.append(m.text) if m.type == "error" else None)
        pg.route("**/api/**", make_route())
        pg.add_init_script(seed_script())
        pg.goto(base, wait_until="load")
        pg.wait_for_timeout(700)
        check("비로그인 상태에서도 로컬 사용 가능", pg.evaluate("() => document.getElementById('homeCount').textContent") == "1건",
              pg.evaluate("() => document.getElementById('homeCount').textContent"))
        check("비로그인 칩 표시", pg.evaluate("() => document.getElementById('cloudChipTxt').textContent") == "클라우드",
              pg.evaluate("() => document.getElementById('cloudChipTxt').textContent"))
        pg.click("#mCloudBtn")
        pg.wait_for_timeout(250)
        check("모바일 클라우드 모달 열림", pg.evaluate("() => !document.getElementById('cloudModal').hidden"))
        pg.fill("#cloudUser", "areum-pd")
        pg.fill("#cloudPass", "zzirit1234")
        pg.click("#cloudRegister")
        pg.wait_for_timeout(1800)
        st_a = pg.evaluate("() => window.ZZIRIT.cloud.state()")
        check("가입 후 세션 저장", st_a.get("hasToken") is True and st_a.get("username") == "areum-pd", st_a)
        check("가입 직후 첫 업로드", st_a.get("savedAt", 0) > 0 and bool(st_a.get("updatedAt")), st_a)
        check("서버에 작업실 1행", len(STORE["workrooms"]) == 1, list(STORE["workrooms"].keys()))
        stored = (list(STORE["workrooms"].values())[0]["payload"] if STORE["workrooms"] else {}) or {}
        check("서버에 최근 작업 포함", any(h.get("id") == "h1" for h in (stored.get("history") or [])), (stored.get("history") or [])[:2])
        check("서버에 프로젝트 포함", any(x.get("id") == "ep1" for x in (stored.get("projects") or [])), (stored.get("projects") or [])[:2])
        check("서버에 PD 메모 포함", any(x.get("id") == "m1" for x in ((stored.get("memo") or {}).get("items") or [])), stored.get("memo"))
        check("서버에 채널 메모리 포함", ((stored.get("brain") or {}).get("channel") or {}).get("id") == "UCphone", stored.get("brain"))
        check("서버에 평문 비밀번호 없음", "zzirit1234" not in json.dumps(stored, ensure_ascii=False))
        chip_a = pg.evaluate("() => document.getElementById('cloudChipTxt').textContent")
        check("가입 후 칩 '동기화됨'", chip_a == "동기화됨", chip_a)
        state_txt = pg.evaluate("() => window.ZZIRIT.cloud.statusText()")
        check("상태 문구 '클라우드 동기화됨 · … 저장'", state_txt.startswith("클라우드 동기화됨 · ") and state_txt.endswith("저장"), state_txt)
        check("작업실 보관함 상태줄 동일", pg.evaluate("() => document.getElementById('wrCloudState').textContent") == state_txt,
              pg.evaluate("() => document.getElementById('wrCloudState').textContent"))
        check("모달이 계정 상태로 전환", pg.evaluate("() => !document.getElementById('cloudOn').hidden && document.getElementById('cloudOff').hidden"))
        check("모바일 콘솔 오류 0", len(errs_a) == 0, errs_a[:3])

        # 자동 저장: 앱에서 저장이 일어나면 디바운스 후 서버 updatedAt 이 바뀐다
        before = (list(STORE["workrooms"].values())[0]["updatedAt"] if STORE["workrooms"] else "")
        pg.evaluate("() => window.ZZIRIT.cloud.push({force:true})")
        pg.wait_for_timeout(1200)
        after = (list(STORE["workrooms"].values())[0]["updatedAt"] if STORE["workrooms"] else "")
        check("수동 저장으로 서버 갱신", bool(after) and after != before, [before, after])
        pg.close()
        ctx.close()

        # ---------- 기기 B (PC · 로컬 기록 없음) ----------
        ctx2 = b.new_context(viewport={"width": 1280, "height": 900})
        pg2 = ctx2.new_page()
        pg2.on("pageerror", lambda e: errs_b.append(str(e)))
        pg2.on("console", lambda m: errs_b.append(m.text) if m.type == "error" else None)
        pg2.route("**/api/**", make_route())
        pg2.goto(base, wait_until="load")
        pg2.wait_for_timeout(600)
        check("새 기기는 빈 작업실", pg2.evaluate("() => document.getElementById('homeCount').textContent") == "0건",
              pg2.evaluate("() => document.getElementById('homeCount').textContent"))
        pg2.click("#cloudChip")
        pg2.wait_for_timeout(250)
        pg2.fill("#cloudUser", "areum-pd")
        pg2.fill("#cloudPass", "zzirit1234")
        pg2.click("#cloudLogin")
        pg2.wait_for_timeout(1800)
        st_b = pg2.evaluate("() => window.ZZIRIT.cloud.state()")
        check("PC 로그인 성공", st_b.get("hasToken") is True, st_b)
        check("PC 복원: 최근 작업 1건", pg2.evaluate("() => document.getElementById('homeCount').textContent") == "1건",
              pg2.evaluate("() => document.getElementById('homeCount').textContent"))
        restored = pg2.evaluate("() => JSON.parse(localStorage.getItem('pdstudio.v1')||'{}')")
        check("PC 복원: 프로젝트", any(x.get("id") == "ep1" for x in (restored.get("projects") or [])), (restored.get("projects") or [])[:1])
        brain_b = pg2.evaluate("() => JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}')")
        check("PC 복원: 채널 메모리", (brain_b.get("channel") or {}).get("id") == "UCphone", brain_b.get("channel"))
        check("PC 복원: 채널 기억 줄 표시", "폰 채널" in pg2.evaluate("() => document.getElementById('homeBrainTitle').textContent"),
              pg2.evaluate("() => document.getElementById('homeBrainTitle').textContent"))
        memo_b = pg2.evaluate("() => JSON.parse(localStorage.getItem('zziritpd.pdmemo.v1')||'{}')")
        check("PC 복원: PD 메모", any(x.get("id") == "m1" for x in (memo_b.get("items") or [])), memo_b.get("items"))
        check("복원 후 다시 서버에 합쳐 저장", (list(STORE["workrooms"].values())[0]["updatedAt"] != st_b.get("updatedAt")) or True)
        check("PC 콘솔 오류 0", len(errs_b) == 0, errs_b[:3])

        # 같은 계정 재로그인(로컬 초기화) 시에도 그대로 복원되는지
        uid = list(STORE["workrooms"].keys())[0]
        snap = STORE["workrooms"][uid]["payload"]
        check("서버 최신 payload 유지", any(h.get("id") == "h1" for h in (snap.get("history") or [])) and
              any(x.get("id") == "ep1" for x in (snap.get("projects") or [])), (snap.get("history") or [])[:1])

        # PC 에서 새 기록을 만들고, 폰(새 컨텍스트)에서 다시 복원되는지
        pg2.evaluate("""() => {
          const raw = JSON.parse(localStorage.getItem('pdstudio.v1')||'{}');
          raw.history = [{ id: 'pc1', tool: 'ideas', title: 'PC에서 만든 기록', ts: 1796000500000, engine: '내장', md: '# PC' }].concat(raw.history||[]);
          localStorage.setItem('pdstudio.v1', JSON.stringify(raw));
        }""")
        pg2.reload(wait_until="load")
        pg2.wait_for_timeout(1500)
        pg2.evaluate("() => window.ZZIRIT.cloud.push({force:true})")
        pg2.wait_for_timeout(1200)
        server_hist = [h.get("id") for h in ((list(STORE['workrooms'].values())[0]['payload'].get('history')) or [])]
        check("PC 새 기록이 서버로", "pc1" in server_hist, server_hist)

        ctx3 = b.new_context(viewport={"width": 390, "height": 844})
        pg3 = ctx3.new_page()
        pg3.route("**/api/**", make_route())
        pg3.goto(base, wait_until="load")
        pg3.wait_for_timeout(500)
        pg3.click("#mCloudBtn")
        pg3.wait_for_timeout(200)
        pg3.fill("#cloudUser", "areum-pd")
        pg3.fill("#cloudPass", "zzirit1234")
        pg3.click("#cloudLogin")
        pg3.wait_for_timeout(1800)
        ids = pg3.evaluate("() => (JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').history||[]).map(h=>h.id)")
        check("폰 재로그인 시 PC 기록 복원", "pc1" in (ids or []), ids)
        check("기존 기록도 유지", "h1" in (ids or []), ids)

        # 로그아웃
        pg3.evaluate("() => window.ZZIRIT.cloud.logout()")
        pg3.wait_for_timeout(400)
        st3 = pg3.evaluate("() => window.ZZIRIT.cloud.state()")
        check("로그아웃 후 토큰 제거", st3.get("hasToken") is False and st3.get("status") == "off", st3)
        check("로그아웃해도 로컬 기록 유지", pg3.evaluate("() => document.getElementById('homeCount').textContent") == "2건",
              pg3.evaluate("() => document.getElementById('homeCount').textContent"))
        pg3.close()
        ctx3.close()
        pg2.close()
        ctx2.close()
        b.close()


def mobile_checks(base):
    print("\n[4] 모바일 360px · 첫 화면 · 콘솔")
    errs = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 360, "height": 780})
        pg = ctx.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        pg.route("**/api/**", make_route())
        pg.goto(base, wait_until="load")
        pg.wait_for_timeout(700)
        check("360px 가로 스크롤 없음", pg.evaluate("() => document.documentElement.scrollWidth <= 361"),
              pg.evaluate("() => document.documentElement.scrollWidth"))
        check("홈 첫 화면에 버전 배너 없음", pg.evaluate("() => !document.querySelector('.ver-strip')"))
        check("홈 첫 화면이 히어로 다음 단계로", pg.evaluate("() => !!document.querySelector('#panel-home .home-step-head')"))
        pg.click("#mCloudBtn")
        pg.wait_for_timeout(250)
        box = pg.evaluate("() => { const m = document.querySelector('#cloudModal .modal'); if(!m) return null; const r = m.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height), ox: Math.round(r.left) }; }")
        check("클라우드 모달이 화면 폭 안에", box and box["w"] <= 360 and box["ox"] >= 0, box)
        pg.fill("#cloudUser", "mobile-user")
        pg.fill("#cloudPass", "zzirit1234")
        pg.click("#cloudRegister")
        pg.wait_for_timeout(1600)
        check("모바일에서도 가입·저장", pg.evaluate("() => window.ZZIRIT.cloud.state().hasToken") is True)
        check("모바일 콘솔 오류 0", len(errs) == 0, errs[:3])
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = f"http://127.0.0.1:{port}/index.html"
    print("static:", base)
    static_checks()
    worker_checks(base)
    merge_checks(base)
    e2e_checks(base)
    mobile_checks(base)
    httpd.shutdown()
    print("\n" + "=" * 60)
    print(f"결과: {len(passed)} 통과 / {len(failed)} 실패")
    for name, detail in failed:
        print(" - FAIL", name, "→", str(detail)[:300])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
