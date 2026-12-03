#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.2.2 QA 패치 검증 — 실서버 재검증에서 남은 4건 + 보안 2건
A. 02 ACT 이어쓰기 메타 씬(‘비교 및 폐기 사유’) 제거 — 프롬프트·파서·서버·렌더러
B. 모든 모달 불투명 본체 + 현재 화면 중앙 고정(페이지 맨 아래에서 열어도)
C. 설정 모달 개발자용 문구 교체
D. 보안 — 로그인 5회 실패 잠금(D1) · AI 엔드포인트 IP당 분당 12회
E. 보존 — 금칙어 0건 · sw 캐시 4.2.2 · 기존 기능/테스트 유지

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v422.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import sqlite3
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.environ.get("ZZIRIT_SHOT_DIR") or os.path.join(ROOT, "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)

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
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


# ---------------------------------------------------------------- 소스 읽기
INDEX = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
WORKER = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
WORKER_API = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
SW = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

# ---------------------------------------------------------------- JS harness
JS_LOAD_WORKER = r"""
async () => {
  const txt = await (await fetch('/_worker.js', {cache: 'no-store'})).text();
  const marker = '/* ============================================================\n   Cloudflare Pages';
  const cut = txt.indexOf(marker);
  const body = cut > 0 ? txt.slice(0, cut) : txt;
  const factory = new Function(body + '\nreturn { handleApi, aiRateLimit, rateLimit, loginGuardState, loginGuardFail, loginGuardClear, LOGIN_MAX_FAILS, LOGIN_LOCK_MS, AI_RL_CAP, AI_RL_PATHS, cleanJsonTableFields, isMetaSceneItem, stripMdTables, pbkdf2Hash, b64u };');
  window.__DT = factory();
  return { ok: true, cut: cut > 0 };
}
"""

JS_DB = r"""
function makeDB() {
  const users = [], sessions = [], guard = new Map(), rates = new Map();
  function first(sql, a) {
    if (/^CREATE TABLE/i.test(sql)) return { success: true };
    if (/SELECT 1 AS ok/i.test(sql)) return { ok: 1 };
    if (/FROM users WHERE username = \?/i.test(sql)) { const u = users.find(x => x.username === a[0]); return u ? Object.assign({}, u) : null; }
    if (/INSERT INTO login_guard/i.test(sql)) {
      const k = a[0] + '|' + a[1];
      const cur = guard.get(k) || { scope: a[0], guard_key: a[1], fails: 0, locked_until: 0, updated_at: 0 };
      cur.fails += 1; cur.updated_at = a[2]; guard.set(k, cur);
      return { fails: cur.fails };
    }
    if (/INSERT INTO rate_limits/i.test(sql)) {
      const k = a[0] + '|' + a[1];
      const cur = rates.get(k) || { window_start: -1, hits: 0 };
      cur.hits = (cur.window_start === a[2]) ? cur.hits + 1 : 1;
      cur.window_start = a[2]; rates.set(k, cur);
      return { hits: cur.hits };
    }
    return null;
  }
  function run(sql, a) {
    if (/^CREATE TABLE/i.test(sql)) return { success: true };
    if (/UPDATE login_guard/i.test(sql)) {
      const k = a[2] + '|' + a[3];
      const cur = guard.get(k); if (cur) { cur.fails = 0; cur.locked_until = a[0]; cur.updated_at = a[1]; }
      return { success: true };
    }
    if (/DELETE FROM login_guard/i.test(sql)) {
      guard.delete(a[0] + '|' + a[1]); guard.delete(a[2] + '|' + a[3]);
      return { success: true };
    }
    if (/INSERT INTO sessions/i.test(sql)) { sessions.push(a); return { success: true }; }
    if (/DELETE FROM sessions/i.test(sql)) return { success: true };
    return { success: true };
  }
  function all(sql, a) {
    if (/SELECT locked_until FROM login_guard/i.test(sql)) {
      const out = [];
      [[a[0], a[1]], [a[2], a[3]]].forEach(([s, k]) => {
        const cur = guard.get(s + '|' + k);
        if (cur) out.push({ locked_until: cur.locked_until });
      });
      return { results: out };
    }
    return { results: [] };
  }
  return {
    __users: users, __guard: guard, __rates: rates,
    prepare(sql) {
      const st = { _a: [], bind(...a) { st._a = a; return st; }, first: async () => first(sql, st._a), run: async () => run(sql, st._a), all: async () => all(sql, st._a) };
      return st;
    }
  };
}
function zzPost(path, body, ip) {
  return new Request('https://zzirit-pd.pages.dev' + path, {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'cf-connecting-ip': ip },
    body: JSON.stringify(body || {})
  });
}
function zzGet(path, ip) {
  return new Request('https://zzirit-pd.pages.dev' + path, { method: 'GET', headers: { 'cf-connecting-ip': ip } });
}
async function mkUser(db, id, username, password) {
  const saltBytes = new Uint8Array([7,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15]);
  const base = await crypto.subtle.importKey('raw', new TextEncoder().encode(password), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', salt: saltBytes, iterations: 100000, hash: 'SHA-256' }, base, 256);
  const bytes = new Uint8Array(bits);
  const b64u = btoa(String.fromCharCode.apply(null, bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  const salt = btoa(String.fromCharCode.apply(null, saltBytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  db.__users.push({ id: id, username: username, password_hash: b64u, salt: salt, iterations: 100000, created_at: '' });
  return { hash: b64u, salt: salt };
}
"""

JS_LOGIN = r"""
async () => {
  const api = window.__DT;
  const db = makeDB();
  const env = { DB: db, GEMINI_API_KEY: 'test-key' };
  const ip = '203.0.113.9';
  const codes = [];
  for (let i = 0; i < 5; i++) {
    const r = await api.handleApi(zzPost('/api/auth/login', { username: 'brute_target', password: 'wrong-password' }, ip), env);
    codes.push(r.status);
  }
  const lockedRes = await api.handleApi(zzPost('/api/auth/login', { username: 'brute_target', password: 'wrong-password' }, ip), env);
  const lockedBody = await lockedRes.json();
  const otherIpRes = await api.handleApi(zzPost('/api/auth/login', { username: 'another_user', password: 'x' }, '198.51.100.7'), env);

  /* 성공하면 카운터가 지워지는지 */
  await mkUser(db, 11, 'areum_test', 'good-pass-1234');
  const okIp = '192.0.2.10';
  for (let i = 0; i < 4; i++) await api.handleApi(zzPost('/api/auth/login', { username: 'areum_test', password: 'nope' }, okIp), env);
  const good = await api.handleApi(zzPost('/api/auth/login', { username: 'areum_test', password: 'good-pass-1234' }, okIp), env);
  const goodBody = await good.json();
  const stateAfter = await api.loginGuardState(env, okIp, 'areum_test');
  const nextWrong = await api.handleApi(zzPost('/api/auth/login', { username: 'areum_test', password: 'nope' }, okIp), env);

  /* 계정 기준 잠금: 다른 IP에서 같은 계정으로도 막히는지 */
  const accLock = await api.handleApi(zzPost('/api/auth/login', { username: 'brute_target', password: 'wrong-password' }, '198.51.100.99'), env);

  return {
    codes: codes, lockedStatus: lockedRes.status, lockedBody: lockedBody,
    retryHeader: lockedRes.headers.get('retry-after'),
    otherIpStatus: otherIpRes.status,
    goodStatus: good.status, goodOk: goodBody.ok, goodToken: !!goodBody.token,
    stateAfter: stateAfter, nextWrongStatus: nextWrong.status,
    accountLockStatus: accLock.status,
    maxFails: api.LOGIN_MAX_FAILS, lockMs: api.LOGIN_LOCK_MS
  };
}
"""

JS_RATE = r"""
async () => {
  const api = window.__DT;
  const db = makeDB();
  const env = { DB: db, GEMINI_API_KEY: 'test-key' };
  const ip = '192.0.2.44';
  const seq = [];
  for (let i = 0; i < 13; i++) {
    const r = await api.aiRateLimit(zzPost('/api/generate', { prompt: 'x' }, ip), env);
    seq.push(r ? r.cap : 0);
  }
  const otherIp = await api.aiRateLimit(zzPost('/api/generate', { prompt: 'x' }, '192.0.2.45'), env);
  const notAi = await api.aiRateLimit(zzPost('/api/auth/login', { username: 'a', password: 'b' }, ip), env);
  const healthExempt = await api.aiRateLimit(zzPost('/api/generate?health=1', { prompt: 'x' }, ip), env);
  const getExempt = await api.aiRateLimit(zzGet('/api/generate', ip), env);
  const studioSeq = [];
  for (let i = 0; i < 13; i++) {
    const r = await api.aiRateLimit(zzPost('/api/studio/package', {}, ip), env);
    studioSeq.push(r ? r.cap : 0);
  }

  /* handleApi 통합: 같은 IP로 12회를 채운 뒤 13번째는 Gemini 호출 전에 429 */
  const ip2 = '192.0.2.77';
  for (let i = 0; i < 12; i++) await api.aiRateLimit(zzPost('/api/generate', { prompt: 'x' }, ip2), env);
  const blocked = await api.handleApi(zzPost('/api/generate', { prompt: 'x' }, ip2), env);
  const blockedBody = await blocked.json();

  const health = await api.handleApi(zzGet('/api/health', '192.0.2.88'), env);
  const healthBody = await health.json();

  return {
    seq: seq, otherIp: otherIp, notAi: notAi, healthExempt: healthExempt, getExempt: getExempt,
    studioSeq: studioSeq,
    blockedStatus: blocked.status, blockedBody: blockedBody,
    blockedRetry: blocked.headers.get('retry-after'),
    healthStatus: health.status, healthBody: healthBody,
    cap: api.AI_RL_CAP, paths: api.AI_RL_PATHS
  };
}
"""

JS_ACT = r"""
() => {
  const T = window.ZZIRIT.jsonTools;
  const meta = { label: '비교 및 폐기 사유', title: '', screen: '표 형식의 텍스트 데이터', sound: '', subtitle: '', line: '', risk: '', tension: 5 };
  const meta2 = { label: '기존 클리셰', title: '기존 클리셰', screen: '표 형식의 텍스트 데이터', sound: '', subtitle: '', line: '', risk: '' };
  const meta3 = { label: '폐기 이유', title: '', screen: '', sound: '', subtitle: '', line: '', risk: '' };
  const metaLong = { label: '비교 및 폐기 사유', title: '', screen: '표 형식의 텍스트 데이터', sound: '', subtitle: '', line: '기존 클리셰는 오늘은 해봤습니다 형식이고 폐기 이유는 이미 수백 편이 있어서입니다. '.repeat(3), risk: '' };
  const normal = [1, 2, 3, 4, 5].map(i => ({
    label: '씬 ' + i, title: '콜드 오픈 인서트 ' + i, screen: '현장 컷 ' + i, sound: '현장음',
    subtitle: '자막 ' + i, line: ('대사입니다. 이 장면에서 숫자가 먼저 보입니다. ').repeat(6), risk: '변수', tension: 6
  }));
  const kept = { label: '씬 6', title: '클리셰를 버린 3초', screen: '비교 화면', sound: '정적', subtitle: '자막', line: ('왜 이 뻔한 구성을 버렸는지 화면으로 보여줍니다. ').repeat(4), risk: '', tension: 7 };

  const act = { n: 1, start: 0, end: 600 };
  const f = { title: 't', minutes: 60, acts: [{ n: 1, start: 0, end: 600, targetChars: 7000, title: 'A' }], scenes: [] };
  const scenes = T.actScenes(f, act, [meta, ...normal]);
  const scenes2 = T.actScenes(f, act, [normal[0], meta2, meta3, ...normal.slice(1)]);
  const withLegit = T.actScenes(f, act, [meta, kept, ...normal.slice(0, 3)]);
  const withLong = T.actScenes(f, act, [metaLong, ...normal]);

  const stored = {
    acts: [{ n: 1, start: 0, end: 600, scenes: [meta, ...normal] }],
    scenes: [{ act: 1, ...meta }, ...normal.map(s => ({ act: 1, ...s }))]
  };
  const changed = T.sanitizeActs(stored);

  /* 프롬프트 문구 */
  const prompt = T.actPrompt({ title: 't', minutes: 60, tone: 'doc', acts: [{ n: 1, start: 0, end: 600, targetChars: 7000, title: 'A' }], outline: { acts: [{ n: 1, start: 0, end: 600, title: 'A' }] } }, 1, { text: 'ctx', lastTwo: [], open: [] });

  return {
    firstTitle: scenes[0] && scenes[0].title,
    firstLine: scenes[0] && scenes[0].line.length,
    len1: scenes.length, len2: scenes2.length, len3: withLegit.length, len4: withLong.length,
    longFirst: withLong[0] && withLong[0].title,
    isMetaLong: T.isMetaScene(metaLong),
    anyEmptyLine: scenes.concat(scenes2).some(s => !String(s.line || '').trim()),
    anyMetaTitle: scenes.concat(scenes2).some(s => /비교|폐기|클리셰 분석/.test(String(s.title || '') + String(s.label || ''))),
    keptTitle: withLegit.map(s => s.title),
    storedChanged: changed,
    storedActsLen: stored.acts[0].scenes.length,
    storedScenesLen: stored.scenes.length,
    storedNos: stored.scenes.map(s => s.no),
    promptHasRule: /비교표·폐기 사유·클리셰 분석 같은 메타 섹션을 절대 쓰지 말고/.test(prompt),
    promptHasFirstScene: /01번 콜드 오픈 촬영 씬부터/.test(prompt),
    promptHasNoEmptyLine: /line\(대사\)은 절대 비우지 않는다/.test(prompt),
    isMeta: [T.isMetaScene(meta), T.isMetaScene(meta2), T.isMetaScene(meta3), T.isMetaScene(normal[0]), T.isMetaScene(kept)]
  };
}
"""

JS_SERVER_META = r"""
async () => {
  const txt = await (await fetch('/_worker.js', {cache: 'no-store'})).text();
  const marker = '/* ============================================================\n   Cloudflare Pages';
  const body = txt.slice(0, txt.indexOf(marker));
  const factory = new Function(body + '\nreturn { cleanJsonTableFields, stripMdTables };');
  const api = factory();
  const arr = [
    { label: '비교 및 폐기 사유', title: '', screen: '표 형식의 텍스트 데이터', sound: '', subtitle: '', line: '', risk: '', tension: 5 },
    { label: '씬 1', title: '콜드 오픈', screen: '현장 컷', sound: '현장음', subtitle: '자막', line: '대사입니다. '.repeat(6), risk: '', tension: 6 },
    { label: '씬 2', title: '인터뷰', screen: '인터뷰 컷', sound: 'BGM', subtitle: '자막', line: '대사입니다. '.repeat(6), risk: '', tension: 7 }
  ];
  const out = api.cleanJsonTableFields(JSON.stringify(arr));
  const parsed = JSON.parse(out);
  return { count: parsed.length, firstTitle: parsed[0].title, titles: parsed.map(x => x.title), hasMeta: parsed.some(x => /비교|폐기/.test(x.title + x.label)) };
}
"""

JS_MODAL_STATE = r"""
(id) => {
  const back = document.getElementById(id);
  const box = back.querySelector('.modal');
  const cs = getComputedStyle(back), mcs = getComputedStyle(box);
  const r = box.getBoundingClientRect(), br = back.getBoundingClientRect();
  const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
  const topEl = document.elementFromPoint(cx, cy);
  return {
    hidden: back.hidden,
    pos: cs.position, display: cs.display, z: cs.zIndex,
    backBg: cs.backgroundColor, blur: cs.backdropFilter,
    backRect: [Math.round(br.left), Math.round(br.top), Math.round(br.width), Math.round(br.height)],
    modalBg: mcs.backgroundColor, modalOpacity: mcs.opacity,
    rect: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
    centerDelta: [Math.round(cx - window.innerWidth / 2), Math.round(cy - window.innerHeight / 2)],
    insideTopEl: !!(topEl && box.contains(topEl)),
    scrollY: window.scrollY, vh: window.innerHeight, vw: window.innerWidth,
    parentIsBody: back.parentElement === document.body
  };
}
"""


def run_sql_checks():
    print("\n[SQL] 새 D1 테이블·잠금 쿼리 (SQLite 문법·의미)")
    sqls = re.findall(r"'(?:INSERT|SELECT|UPDATE|DELETE|CREATE|ON CONFLICT|RETURNING)[^']*'", WORKER)
    sqls = [s[1:-1].replace("\\n", "\n") for s in sqls]
    guard_create = [s for s in sqls if "CREATE TABLE IF NOT EXISTS login_guard" in s]
    guard_insert = [s for s in sqls if s.startswith("INSERT INTO login_guard")]
    guard_select = [s for s in sqls if s.startswith("SELECT locked_until FROM login_guard")]
    guard_update = [s for s in sqls if s.startswith("UPDATE login_guard")]
    guard_delete = [s for s in sqls if s.startswith("DELETE FROM login_guard")]
    rate_create = [s for s in sqls if "CREATE TABLE IF NOT EXISTS rate_limits" in s]
    rate_insert = [s for s in sqls if s.startswith("INSERT INTO rate_limits")]
    rate_upsert = [s for s in sqls if s.startswith("ON CONFLICT(scope, bucket_key) DO UPDATE")]
    rate_returning = [s for s in sqls if s.strip() == "RETURNING hits"]
    check("SQL login_guard CREATE", len(guard_create) == 1, guard_create)
    check("SQL login_guard INSERT ... RETURNING", len(guard_insert) == 1 and "RETURNING fails" in guard_insert[0], guard_insert)
    check("SQL login_guard SELECT", len(guard_select) == 1, guard_select)
    check("SQL login_guard UPDATE", len(guard_update) == 1, guard_update)
    check("SQL login_guard DELETE", len(guard_delete) == 1, guard_delete)
    check("SQL rate_limits CREATE", len(rate_create) == 1, rate_create)
    check("SQL rate_limits INSERT + upsert + RETURNING", len(rate_insert) == 1 and len(rate_upsert) == 1 and len(rate_returning) == 1, [rate_insert, rate_upsert, rate_returning])
    if not (guard_create and guard_insert and guard_select and guard_update and guard_delete and rate_create and rate_insert and rate_upsert):
        return
    guard_insert_sql = guard_insert[0]
    rate_insert_sql = rate_insert[0] + (" " + rate_upsert[0] if rate_upsert else "") + (" " + rate_returning[0] if rate_returning else "")
    try:
        db = sqlite3.connect(":memory:")
        db.execute(guard_create[0])
        db.execute(rate_create[0])
        check("SQL 실행: CREATE TABLE", True)
        fails = None
        for _ in range(5):
            row = db.execute(guard_insert_sql, ("ip", "1.1.1.1", 1700000000000)).fetchone()
            fails = row[0]
        check("SQL 실행: 실패 5회 카운트", fails == 5, fails)
        db.execute(guard_update[0], (1700000600000, 1700000000000, "ip", "1.1.1.1"))
        row = db.execute(guard_select[0], ("ip", "1.1.1.1", "account", "x")).fetchone()
        check("SQL 실행: 잠금 시각 저장/조회", row and row[0] == 1700000600000, row)
        db.execute(guard_delete[0], ("ip", "1.1.1.1", "account", "x"))
        row = db.execute(guard_select[0], ("ip", "1.1.1.1", "account", "x")).fetchone()
        check("SQL 실행: 성공 시 삭제", row is None, row)
        hits = []
        for _ in range(3):
            row = db.execute(rate_insert_sql, ("ai", "/api/generate", 29000000, 1700000000000)).fetchone()
            hits.append(row[0])
        check("SQL 실행: AI 분당 카운터 1→2→3", hits == [1, 2, 3], hits)
        row = db.execute(rate_insert_sql, ("ai", "/api/generate", 29000001, 1700000060000)).fetchone()
        check("SQL 실행: 다음 분 창은 1부터", row[0] == 1, row)
    except Exception as e:
        check("SQL 실행", False, repr(e))


def main():
    httpd, port = start_server()
    base = f"http://127.0.0.1:{port}/index.html"
    print(f"[server] {base}")

    run_sql_checks()

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
        pg.on("console", lambda m: errors.append("console.error: " + m.text) if m.type == "error" else None)
        pg.goto(base, wait_until="networkidle", timeout=90000)
        pg.wait_for_timeout(700)

        print("\n[A] 02 ACT 이어쓰기 메타 씬 제거")
        check("페이지 JS 오류 없음", not errors, errors[:4])
        loaded = pg.evaluate(JS_LOAD_WORKER)
        check("테스트용 워커 로드", loaded.get("ok") and loaded.get("cut"), loaded)
        pg.evaluate("(() => {" + JS_DB + "\nwindow.makeDB=makeDB; window.zzPost=zzPost; window.zzGet=zzGet; window.mkUser=mkUser;})()")

        act = pg.evaluate(JS_ACT)
        check("메타 항목 3종 판정", act["isMeta"][:3] == [True, True, True], act["isMeta"])
        check("긴 대사가 붙은 메타 블록도 제거", act["isMetaLong"] and act["len4"] == 5 and "폐기" not in (act["longFirst"] or ""), [act["isMetaLong"], act["len4"], act["longFirst"]])
        check("정상 씬 2종은 유지", act["isMeta"][3:] == [False, False], act["isMeta"])
        check("01번 씬에 '비교 및 폐기 사유' 없음", act["firstTitle"] and "폐기" not in act["firstTitle"], act["firstTitle"])
        check("필터 후 5씬 유지", act["len1"] == 5, act["len1"])
        check("중간 메타 2건 제거", act["len2"] == 5, act["len2"])
        check("빈 대사 씬 없음", not act["anyEmptyLine"])
        check("메타 제목 씬 없음", not act["anyMetaTitle"])
        check("대사 있는 '클리셰' 씬은 살아남음", "클리셰를 버린 3초" in (act["keptTitle"] or []), act["keptTitle"])
        check("저장된 기획 정리(sanitize)", act["storedChanged"] and act["storedActsLen"] == 5 and act["storedScenesLen"] == 5, [act["storedActsLen"], act["storedScenesLen"]])
        check("정리 후 씬 번호 1..5", act["storedNos"] == [1, 2, 3, 4, 5], act["storedNos"])
        check("프롬프트: 메타 섹션 금지 문구", act["promptHasRule"] and act["promptHasFirstScene"], [act["promptHasRule"], act["promptHasFirstScene"]])
        check("프롬프트: 대사 비우지 않기", act["promptHasNoEmptyLine"])

        server_meta = pg.evaluate(JS_SERVER_META)
        check("서버 파서도 메타 제거", server_meta["count"] == 2 and not server_meta["hasMeta"], server_meta)

        print("\n[B] 모든 모달 — 불투명 본체 + 현재 화면 중앙")
        long_page = """() => {
          const d = document.createElement('div');
          d.id = 'zzLong';
          d.style.height = '2600px';
          document.body.appendChild(d);
          return document.body.scrollHeight;
        }"""
        pg.evaluate(long_page)
        pg.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        pg.wait_for_timeout(250)

        for mid, opener, label in [
            ("newsModal", "ZZIRIT.openNews()", "업데이트 소식"),
            ("settingsModal", "ZZIRIT.openSettings()", "설정"),
            ("cloudModal", "ZZIRIT.openCloud()", "클라우드 작업실"),
        ]:
            before = pg.evaluate("window.scrollY")
            pg.evaluate(opener)
            pg.wait_for_timeout(450)
            st = pg.evaluate(JS_MODAL_STATE, mid)
            check(f"{label}: 뷰포트 중앙(Δ≤2px)", abs(st["centerDelta"][0]) <= 2 and abs(st["centerDelta"][1]) <= 2, st["centerDelta"])
            check(f"{label}: fixed·flex·z9999", st["pos"] == "fixed" and st["display"] == "flex" and st["z"] == "9999", [st["pos"], st["display"], st["z"]])
            check(f"{label}: 백드롭 rgba(0,0,0,0.88)+blur", "0.88" in st["backBg"] and "blur(12px)" in st["blur"], [st["backBg"], st["blur"]])
            check(f"{label}: 본체 불투명 #12121a", st["modalBg"] == "rgb(18, 18, 26)" and st["modalOpacity"] == "1", [st["modalBg"], st["modalOpacity"]])
            check(f"{label}: 화면 맨 위에 그려짐(중앙 elementFromPoint)", st["insideTopEl"], st["rect"])
            check(f"{label}: body 바로 아래", st["parentIsBody"])
            check(f"{label}: 스크롤 위치 유지", abs(st["scrollY"] - before) <= 1, [before, st["scrollY"]])
            pg.screenshot(path=os.path.join(SHOT_DIR, f"zzirit-v422-{mid}-bottom.png"))
            pg.evaluate("document.getElementById('%s').hidden = true" % mid)

        pg.evaluate("document.documentElement.setAttribute('data-theme','light')")
        pg.evaluate("ZZIRIT.openSettings()")
        pg.wait_for_timeout(300)
        light = pg.evaluate(JS_MODAL_STATE, "settingsModal")
        check("라이트 테마 설정 모달 #ffffff", light["modalBg"] == "rgb(255, 255, 255)", light["modalBg"])
        pg.evaluate("document.getElementById('settingsModal').hidden = true")
        pg.evaluate("document.documentElement.removeAttribute('data-theme')")

        print("\n[C] 설정 모달 문구")
        settings_text = pg.evaluate("document.getElementById('settingsModal').textContent.replace(/\\s+/g,' ')")
        check("개발자용 문구 0건", "파일을 그대로 배포하면" not in settings_text and "서버에서 호출하는 구조" not in settings_text, settings_text[:200])
        check("새 안내 문구", "입력한 개인 키는 이 브라우저에만 저장되며 외부 서버에 보관되지 않습니다." in settings_text)
        check("소스에 옛 문구 없음", "파일을 그대로 배포하면" not in INDEX and "서버에서 호출하는 구조로 옮기세요" not in INDEX)

        print("\n[D] 보안 — 로그인 잠금 · AI 속도 제한")
        login = pg.evaluate(JS_LOGIN)
        check("잠금 상수 5회·12분", login["maxFails"] == 5 and login["lockMs"] == 720000, [login["maxFails"], login["lockMs"]])
        check("1~5회 실패는 401", login["codes"] == [401, 401, 401, 401, 401], login["codes"])
        check("6번째는 429 잠금", login["lockedStatus"] == 429 and login["lockedBody"].get("code") == "locked", [login["lockedStatus"], login["lockedBody"]])
        check("retry-after 헤더(10~15분)", int(login["retryHeader"] or 0) > 600, login["retryHeader"])
        check("다른 IP는 영향 없음", login["otherIpStatus"] == 401, login["otherIpStatus"])
        check("잠금은 계정 기준으로도 적용", login["accountLockStatus"] == 429, login["accountLockStatus"])
        check("성공 로그인은 통과", login["goodStatus"] == 200 and login["goodOk"] and login["goodToken"], [login["goodStatus"], login["goodOk"]])
        check("성공 시 잠금 카운터 해제", login["stateAfter"].get("locked") is False, login["stateAfter"])
        check("해제 뒤 다시 401", login["nextWrongStatus"] == 401, login["nextWrongStatus"])

        rate = pg.evaluate(JS_RATE)
        check("AI 한도 12회", rate["cap"] == 12, rate["cap"])
        check("AI 경로 3종", set(rate["paths"]) == {"/api/generate", "/api/studio/package", "/api/studio/diagnose"}, rate["paths"])
        check("12회까지 통과·13번째 429", rate["seq"][:12] == [0] * 12 and rate["seq"][12] == 12, rate["seq"])
        check("다른 IP는 별도 카운터", rate["otherIp"] is None, rate["otherIp"])
        check("AI 아닌 경로는 제한 없음", rate["notAi"] is None)
        check("헬스체크(?health=1) 예외", rate["healthExempt"] is None)
        check("GET /api/generate 헬스 프로브 예외", rate["getExempt"] is None)
        check("studio 경로도 12회 제한", rate["studioSeq"][:12] == [0] * 12 and rate["studioSeq"][12] == 12, rate["studioSeq"])
        check("handleApi 통합 429", rate["blockedStatus"] == 429 and rate["blockedBody"].get("code") == "ai_rate_limited", [rate["blockedStatus"], rate["blockedBody"]])
        check("429에 retry-after", int(rate["blockedRetry"] or 0) >= 1, rate["blockedRetry"])
        hb = rate["healthBody"]
        check("/api/health 에 새 한도 노출", hb.get("rateLimit", {}).get("aiPerMinute") == 12 and hb.get("rateLimit", {}).get("loginMaxFails") == 5, hb.get("rateLimit"))
        check("/api/health capability", "ai-ip-ratelimit" in hb.get("capabilities", []) and "login-lockout" in hb.get("capabilities", []), hb.get("capabilities"))

        print("\n[E] 보존")
        for name, src in [("index.html", INDEX), ("_worker.js", WORKER), ("worker-api.js", WORKER_API), ("sw.js", SW)]:
            low = src.lower()
            check(f"금칙어 0건 · {name}", "피클" not in src and "pickle" not in low)
        check("sw 캐시 4.2.2", "zziritpd-4.2.2" in SW)
        check("worker-api.js 동기화", "aiRateLimit" in WORKER_API and "loginGuardFail" in WORKER_API and "isMetaSceneItem" in WORKER_API)
        check("버전 표기 유지(v4.2)", "v4.2" in INDEX)
        check("최신 소식 4.2.2", "4.2.2 QA 패치" in INDEX)
        check("페이지 JS 오류 없음(전체)", not errors, errors[:4])

        # 모바일 390px에서 한 번 더
        print("\n[B-2] 모바일 390px 모달 중앙")
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        mp = mctx.new_page()
        mp.goto(base, wait_until="networkidle", timeout=90000)
        mp.wait_for_timeout(600)
        mp.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        mp.wait_for_timeout(250)
        for mid, opener in [("newsModal", "ZZIRIT.openNews()"), ("settingsModal", "ZZIRIT.openSettings()"), ("cloudModal", "ZZIRIT.openCloud()")]:
            mp.evaluate(opener)
            mp.wait_for_timeout(400)
            st = mp.evaluate(JS_MODAL_STATE, mid)
            check(f"모바일 {mid}: 중앙", abs(st["centerDelta"][0]) <= 2 and abs(st["centerDelta"][1]) <= 2, st["centerDelta"])
            check(f"모바일 {mid}: 본체 불투명", st["modalBg"] == "rgb(18, 18, 26)" and st["modalOpacity"] == "1", [st["modalBg"], st["modalOpacity"]])
            check(f"모바일 {mid}: 화면 안에 보임", st["insideTopEl"] and st["rect"][1] >= 0, st["rect"])
            mp.evaluate("document.getElementById('%s').hidden = true" % mid)
        mp.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v422-mobile-home.png"))

        browser.close()

    print("\n" + "=" * 60)
    print(f"PASS {len(passed)} · FAIL {len(failed)}")
    if failed:
        for n, d in failed:
            print("  ✗", n, "→", str(d)[:300])
        raise SystemExit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
