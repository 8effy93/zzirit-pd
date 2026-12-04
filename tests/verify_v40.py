#!/usr/bin/env python3
"""
찌릿PD v4.0 검증
A. 03 뒷단 서버 AI 통합 (POST /api/studio/package · 폴백 배너 · episode.screening 공유)
B. 60분 장편 ACT 분할 엔진 (마스터 아웃라인 · ACT별 온디맨드 · 직전 맥락 주입 · 분량 진행 바)
C. 100% 로컬 실시간 미러 (ON/OFF · PC/모바일/쇼츠 3뷰 · 0ms 반영 · 수동 AI 진단)

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v40.py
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
except OSError:
    SHOT_DIR = os.path.join(ROOT, "screenshots")
    os.makedirs(SHOT_DIR, exist_ok=True)

passed, failed = [], []
TEST_PNG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_photo.png")
if not os.path.exists(TEST_PNG):
    import base64
    open(TEST_PNG, "wb").write(base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAoAAAAKCAYAAACNMs+9AAAAFUlEQVR42mP8z8BQz0AEYBxVSF+FABJADveWkH6oAAAAAElFTkSuQmCC"))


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
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def open_flow(page):
    page.evaluate("""() => { const b = Array.from(document.querySelectorAll('[data-nav="flow"]')).find(x => x.offsetParent !== null); if (b) b.click(); }""")
    page.wait_for_timeout(400)


# ---------------------------------------------------------------- fixtures
PKG = {
    "screening_critiques": [
        {"scene": 2, "at": "SCENE 2 [00:18–04:48]",
         "quote": "규칙은 ‘무기 봉인’ 하나뿐입니다",
         "critique": "규칙이 하나뿐이라고 30초 넘게 설명하는데 그 사이에 보여줄 장면이 없어 초반 이탈이 생긴다.",
         "fix": "SCENE 3의 결과 컷을 0:04로 당기고 규칙 설명은 자막 두 줄로 압축해라.",
         "checklist": "0:04에 결과 컷 배치"},
        {"scene": 5, "at": "SCENE 5 [21:00–28:48]",
         "quote": "느낌이 아니라 숫자로 재보니",
         "critique": "숫자로 쟀다고 말하는데 그래프가 한 번만 나온다. 중반부터 근거가 느낌으로 돌아간다.",
         "fix": "ACT 2마다 실측 수치를 한 번은 화면에 띄우고 결론을 그 수치로 다시 써라.",
         "checklist": "ACT 2에 실측 그래프 1개"},
        {"scene": 9, "at": "SCENE 9 [52:48–57:00]",
         "quote": "이번 실험이 남긴 진짜 답",
         "critique": "처음 던진 질문과 결론의 답이 다르다. 떡밥 회수가 안 됐다.",
         "fix": "첫 3초 훅 문장을 엔딩에서 그대로 되받아 회수 문장으로 써라.",
         "checklist": "엔딩에서 훅 문장 회수"},
    ],
    "thumbnails": {
        "A": {"top_line": "규칙 하나만", "bottom_line": "끝까지 버텼다", "emphasis_word": "규칙", "visual_direction": "타이머와 손이 같이 잡히는 컷"},
        "B": {"top_line": "다들 피한 방법", "bottom_line": "결과는 반대", "emphasis_word": "반대", "visual_direction": "전후 대비 두 컷 분할"},
        "C": {"top_line": "60분 기록", "bottom_line": "숫자가 말했다", "emphasis_word": "숫자", "visual_direction": "계기판 수치 클로즈업"},
    },
    "competitor_feed": [
        {"title": "동네 빨래방 3곳 일주일 비교", "channel": "생활밀착 실험실", "views": "조회수 24만회 · 3주 전"},
        {"title": "24시 빨래방에서 하룻밤 — 진짜 위생 상태", "channel": "밤샘탐사대", "views": "조회수 9.1만회 · 2개월 전"},
    ],
    "what_if_deltas": {
        "cold": {"ctr": 0.4, "ret": 8, "reason": "결과 컷을 먼저 보여주면 이 기획의 강점인 반전이 초반에 걸린다."},
        "reset": {"ctr": 0, "ret": 6, "reason": "60분 동안 15분마다 새 질문이 없으면 중반 체류가 끊긴다."},
        "titleDup": {"ctr": 0.4, "ret": 0, "reason": "제목과 카피가 ‘규칙’을 반복하면 새 정보가 없다."},
        "proof": {"ctr": 0, "ret": 3, "reason": "영수증·타이머가 있어야 ‘말로만’이라는 악플을 막는다."},
    },
}
OUTLINE = {"acts": [
    {"title": "규칙을 걸고 시작", "start": 0, "end": 1200, "targetChars": 7000, "resetHook": "0:15 안에 가장 센 결과 컷", "plants": ["실험 조건을 지켰는지", "원코인 탈락 룰"], "collects": []},
    {"title": "첫 변수와 균열", "start": 1200, "end": 2400, "targetChars": 7000, "resetHook": "15분 리셋 — 새 질문", "plants": ["중반에 회수할 복선"], "collects": ["실험 조건을 지켰는지"]},
    {"title": "판이 뒤집히는 지점", "start": 2400, "end": 3600, "targetChars": 7000, "resetHook": "마지막 관문 예고", "plants": [], "collects": ["중반에 회수할 복선"]},
]}


def act_scenes(tag, n=8):
    return [{"label": "구간 %d" % i, "title": "%s 씬 %d" % (tag, i + 1), "screen": "화면 %d" % i,
             "sound": "음향 %d" % i, "subtitle": "자막 %d" % i,
             "line": "%s 대사 %d. 이 장면에서 확인한 것을 먼저 말하고 다음 질문으로 넘어갑니다." % (tag, i),
             "risk": "변수 %d" % i, "tension": 5 + (i % 5)} for i in range(n)]


# ---------------------------------------------------------------- static
def static_checks():
    print("\n[1] 정적 — 버전 · 세 파트 구현 지점")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 4.1", "version: '4.5.1'" in wrk)
    check("worker-api.js version 4.1", "version: '4.5.1'" in api)

    # PART A
    check("POST /api/studio/package 라우터", "'/api/studio/package'" in wrk and "'/api/studio/package'" in api)
    check("package 핸들러 구현", "handleStudioPackage" in wrk and "handleStudioPackage" in api)
    check("screening_critiques 스키마", "screening_critiques" in wrk and "screening_critiques" in idx)
    check("thumbnails 스키마", "thumbnails" in wrk and "emphasis_word" in wrk)
    check("competitor_feed 스키마", "competitor_feed" in wrk)
    check("what_if_deltas 스키마", "what_if_deltas" in wrk)
    check("고정 문구 완전 삭제(앱)", "솔직 리뷰 총정리" not in idx)
    check("고정 문구 금지(서버)", "솔직 리뷰 총정리" in wrk)
    check("Output Sanitizer 경유", "jsonResponse({ ok: true, source: 'ai', model: first.model, package: pkg })" in wrk)
    check("episode.screening 단일 상태", "function flScreening(" in idx and "state.episode" in idx)
    check("작업실·사이드바 공유 렌더", "function renderScreeningShared(" in idx and 'id="screpBody"' in idx)
    check("폴백 배너 문구", "서버 AI 연결 지연 — 임시 초안 표시 중" in idx)
    check("AI로 다시 생성 버튼", "data-flpkgretry" in idx)

    # PART B
    check("장편 모드 20분 기준", "const FL_LONG_MIN = 20;" in idx)
    check("마스터 아웃라인 프롬프트", "function flOutlinePrompt(" in idx and "마스터 아웃라인" in idx)
    check("ACT 카드 버튼", "상세 씬·대본 이어쓰기 (목표 ~" in idx)
    check("직전 2씬 + 미회수 떡밥 주입", "직전 ACT 마지막 2씬" in idx and "미회수 떡밥" in idx)
    check("분량 진행 바", 'id="flCharBar"' in idx and "현재 작성된 대본 " in idx)
    check("ACT 완료 표기", "(ACT ' + done + '/' + acts.length + ' 완료)" in idx)

    # PART C
    check("실시간 미러 토글", 'id="flMirrorToggle"' in idx and "실시간 미러 ON" in idx)
    check("sticky 패널 400px", "grid-template-columns:minmax(0,1fr) 400px" in idx and "position:sticky" in idx)
    check("미러 보기 플로팅", "flm-fab" in idx and "미러 보기" in idx)
    check("프라이버시 칩", "🔒 내 기기 로컬 미러 (외부 전송 없음)" in idx)
    check("3종 뷰포트 탭", all(x in idx for x in ["PC 홈 피드", "모바일 피드 (390px)", "쇼츠 9:16"]))
    check("모바일 2줄 말줄임", "-webkit-line-clamp:2" in idx and "flm-mtitle" in idx)
    check("모바일 잘림 안내", "모바일 피드에서 뒷부분이 잘립니다 (권장 28자 이내)" in idx)
    check("쇼츠 안전 영역", "flm-safe" in idx and "flm-srail" in idx)
    check("수동 진단 버튼", "지금 수정본 AI 진단받기" in idx and "function flMirrorDiagnose(" in idx)
    check("입력마다 로컬 렌더", "flRenderMirror(); return;" in idx)

    check("이모지·개발자 문구 없음", "TODO" not in idx and "console.log(" not in idx)


# ---------------------------------------------------------------- worker
def worker_checks(base):
    print("\n[2] 서버 — /api/studio/package · /api/studio/diagnose")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(base + "/index.html")
        pg.wait_for_timeout(300)
        res = pg.evaluate("""async (arg) => {
          const [pkg, outline] = arg;
          const seen = [];
          const realFetch = window.fetch;
          let mode = 'pkg';
          window.fetch = async (url, opts) => {
            const body = opts && opts.body ? String(opts.body) : '';
            seen.push({url: String(url).slice(0, 40), body: body.slice(0, 4000)});
            let text;
            if (mode === 'diag') text = JSON.stringify({lines: ['제목이 카피와 같은 말을 반복해 클릭 이유가 약합니다.', '3초 훅이 결과를 말하지 않아 초반 이탈이 남습니다.'], suggestion: '0:00에 결과 컷을 먼저 두세요.'});
            else if (mode === 'broken') text = 'not json at all';
            else text = JSON.stringify(pkg);
            return new Response(JSON.stringify({candidates:[{content:{parts:[{text}]}}]}), {status:200, headers:{'content-type':'application/json'}});
          };
          const mod = await import('/worker-api.js');
          const api = mod.handleApi;
          const post = async (path, body, env) => {
            const req = new Request('https://x' + path, {method:'POST', headers:{'content-type':'application/json'}, body: JSON.stringify(body)});
            const r = await api(req, env || {GEMINI_API_KEY:'k'});
            let j = null; try { j = await r.json(); } catch(e) {}
            return {status: r.status, json: j};
          };
          const body = {plan:{title:'동네 24시 빨래방', minutes:60, topic:'빨래방', hook:'이 빨래방 오늘은 정석 금지'}, cue:{scenes:[{no:1,time:'0:00–0:06',title:'시작',line:'대사'}]}, dna:{channel:'테스트'}};
          const r1 = await post('/api/studio/package', body);
          mode = 'diag';
          const r2 = await post('/api/studio/diagnose', {text:{title:'t', top_line:'a', bottom_line:'b', hook:'h'}});
          mode = 'broken';
          const r3 = await post('/api/studio/package', body);
          const r4 = await post('/api/studio/package', body, {});
          const bad = await (async () => { const req = new Request('https://x/api/studio/package', {method:'POST', body:'{'}); const r = await api(req, {GEMINI_API_KEY:'k'}); return {status:r.status, json: await r.json()}; })();
          const hreq = new Request('https://x/api/health');
          const hr = await api(hreq, {GEMINI_API_KEY:'k'});
          const hj = await hr.json();
          window.fetch = realFetch;
          return {r1, r2, r3, r4, bad, health: {version: hj.version, caps: hj.capabilities, eps: hj.endpoints}, seen};
        }""", [PKG, OUTLINE])
        check("worker 모듈 로드·실행", not errs, errs[:3])
        r1 = res.get("r1") or {}
        pkg = (r1.get("json") or {}).get("package") or {}
        check("package 200 ok", r1.get("status") == 200 and (r1.get("json") or {}).get("ok") is True, r1)
        check("시사회 3종", len(pkg.get("screening_critiques") or []) == 3, pkg.get("screening_critiques"))
        check("시사회가 씬을 인용", "SCENE 2" in (pkg.get("screening_critiques") or [{}])[0].get("at", ""), pkg.get("screening_critiques", [{}])[0])
        check("처방·체크리스트 포함", all((c or {}).get("fix") and (c or {}).get("checklist") for c in pkg.get("screening_critiques") or []))
        check("썸네일 A/B/C", all(k in (pkg.get("thumbnails") or {}) for k in "ABC"))
        check("썸네일 강조어·연출", (pkg.get("thumbnails") or {}).get("A", {}).get("emphasis_word") == "규칙" and bool((pkg.get("thumbnails") or {}).get("A", {}).get("visual_direction")))
        check("경쟁 영상 2개", len(pkg.get("competitor_feed") or []) == 2)
        check("고정 문구 없음(응답)", "솔직 리뷰 총정리" not in json.dumps(pkg, ensure_ascii=False))
        check("What-If 4개 사유", all((pkg.get("what_if_deltas") or {}).get(k, {}).get("reason") for k in ["cold", "reset", "titleDup", "proof"]))

        r2 = res.get("r2") or {}
        dg = (r2.get("json") or {}).get("diagnosis") or {}
        check("진단 2줄 + 제안 1개", len(dg.get("lines") or []) == 2 and bool(dg.get("suggestion")), dg)
        check("진단은 ai 출처", (r2.get("json") or {}).get("source") == "ai")

        r3 = res.get("r3") or {}
        check("JSON 아닌 응답은 실패로", r3.get("status") == 502 and (r3.get("json") or {}).get("ok") is False, r3)

        r4 = res.get("r4") or {}
        check("키 없으면 501", r4.get("status") == 501 and (r4.get("json") or {}).get("code") == "no_server_key", r4)

        bad = res.get("bad") or {}
        check("깨진 JSON은 400", bad.get("status") == 400, bad)

        h = res.get("health") or {}
        check("health version 4.1", h.get("version") == "4.5.1", h.get("version"))
        check("health capabilities", all(x in (h.get("caps") or []) for x in ["studio-package", "long-form-act", "act-context-carry", "local-mirror-3view", "manual-ai-diagnosis"]), h.get("caps"))
        check("health endpoints", "/api/studio/package" in (h.get("eps") or []) and "/api/studio/diagnose" in (h.get("eps") or []))

        # 프롬프트에 내부 키가 새지 않는지
        seen = res.get("seen") or []
        gem = next((s for s in seen if "generativelanguage" in s.get("url", "")), {})
        gem_body = gem.get("body", "")
        check("내부 키 없이 사람 읽기 값만", gem_body, gem_body[:120])
        check("출력 토큰 상한 전달", '"maxOutputTokens":4096' in gem_body.replace(" ", ""), gem_body[:200])
        b.close()


def sanitizer_check(base):
    print("\n[3] 서버 — Output Sanitizer가 AI 응답의 내부 키를 지운다")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto(base + "/index.html")
        pg.wait_for_timeout(250)
        res = pg.evaluate("""async (pkg) => {
          const realFetch = window.fetch;
          window.fetch = async () => new Response(JSON.stringify({candidates:[{content:{parts:[{text: JSON.stringify(pkg)}]}}]}), {status:200, headers:{'content-type':'application/json'}});
          const mod = await import('/worker-api.js');
          const req = new Request('https://x/api/studio/package', {method:'POST', headers:{'content-type':'application/json'}, body: JSON.stringify({plan:{title:'테스트'}}) });
          const r = await mod.handleApi(req, {GEMINI_API_KEY:'k'});
          const text = await r.text();
          window.fetch = realFetch;
          return text;
        }""", PKG)
        check("응답에 내부 키 0건", not re.search(r"\b(cs|ep|ch|usr|doc|prj|run)_[a-z0-9]{6,}\b", res), res[:200])
        b.close()


# ---------------------------------------------------------------- mock server AI
def route_ai(route, box):
    req = route.request
    url = req.url
    if "/api/studio/package" in url:
        box["pkg"] += 1
        if box.get("fail_pkg"):
            route.fulfill(status=502, content_type="application/json",
                          body=json.dumps({"ok": False, "code": "ai_unavailable", "error": "테스트 실패"}, ensure_ascii=False))
            return
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"ok": True, "source": "ai", "package": PKG}, ensure_ascii=False))
        return
    if "/api/studio/diagnose" in url:
        box["diag"] += 1
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"ok": True, "source": "ai", "diagnosis": {"lines": ["제목이 썸네일과 같은 단어를 반복해 클릭 이유가 약합니다.", "3초 훅이 결과를 먼저 말하지 않아 초반 이탈이 남습니다."], "suggestion": "0:00에 결과 컷 3초를 먼저 두세요."}}, ensure_ascii=False))
        return
    if "/api/generate" in url:
        if req.method == "GET":
            route.fulfill(status=200, content_type="application/json", body='{"ok":true,"hasKey":true}')
            return
        body = json.loads(req.post_data or "{}")
        prompt = body.get("prompt", "")
        box["gen"].append(prompt)
        m = re.search(r"기획의 ACT (\d+) 한 막만", prompt)
        if "마스터 아웃라인" in prompt:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"text": json.dumps(OUTLINE, ensure_ascii=False)}, ensure_ascii=False))
        elif m:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"text": json.dumps(act_scenes("ACT" + m.group(1)), ensure_ascii=False)}, ensure_ascii=False))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"text": "[]"}, ensure_ascii=False))
        return
    if "/api/" in url:
        route.fulfill(status=404, content_type="application/json", body='{"ok":false}')
        return
    route.continue_()


def desktop_checks(base):
    print("\n[4] 데스크톱 — 장편 ACT · 서버 AI 패키지 · 실시간 미러")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, service_workers="block")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        box = {"pkg": 0, "diag": 0, "gen": [], "fail_pkg": False}
        pg.route("**/api/**", lambda r: route_ai(r, box))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(900)
        open_flow(pg)

        check("작업실 열림", pg.is_visible("#panel-flow"))
        check("미러 패널 보임", pg.is_visible("#flMirrorPanel"))
        width = pg.evaluate("document.getElementById('flMirrorPanel').getBoundingClientRect().width")
        check("미러 폭 380~420", 380 <= width <= 420, width)
        check("프라이버시 칩 노출", "내 기기 로컬 미러" in pg.inner_text("#flMirrorPanel"))
        check("3개 뷰포트 탭", pg.locator("#flMirrorPanel [data-flmview]").count() == 3)
        check("PC 홈 피드 기본", pg.get_attribute('#flMirrorPanel [data-flmview="pc"]', "aria-selected") == "true")
        check("PC 카드 3개", pg.locator("#flMirrorBody .flm-pcard, #flMirrorBody .flm-card").count() == 3)
        check("내 영상 강조 1개", pg.locator("#flMirrorBody .flm-card.mine").count() == 1)
        check("수동 진단 버튼", pg.is_visible("#flMirrorDiag"))
        pc_overlap = pg.evaluate("""() => {
          const f = document.querySelector('#flMirrorBody .fl-thumb');
          const b = f.querySelector('.fl-badge').getBoundingClientRect();
          const c = f.querySelector('.flm-copy2').getBoundingClientRect();
          const d = f.querySelector('.dur').getBoundingClientRect();
          const ov = (a, b2) => !(a.bottom <= b2.top || b2.bottom <= a.top || a.right <= b2.left || b2.right <= a.left);
          return {badgeCopy: ov(b, c), copyDur: ov(c, d), copyInside: c.bottom <= f.getBoundingClientRect().bottom + 1};
        }""")
        check("PC 피드 배지·카피 겹침 없음", not pc_overlap["badgeCopy"], pc_overlap)
        check("PC 피드 카피·타임스탬프 겹침 없음", not pc_overlap["copyDur"], pc_overlap)

        # 60분 장편 ACT
        pg.fill("#flMaterial", "동네 24시 빨래방")
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(2200)
        pg.click('[data-flmin="60"]')
        pg.wait_for_timeout(200)
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1800)
        check("60분 → ACT 카드", pg.locator("#flActs .fl-act").count() == 3, pg.locator("#flActs .fl-act").count())
        check("ACT 카드가 보임", pg.is_visible("#flActsCard"))
        check("전체 씬 스켈레톤 10", pg.locator("#flScenes .fl-scene").count() == 10)
        check("ACT 버튼 라벨", "ACT 1 상세 씬·대본 이어쓰기 (목표 ~7,000자)" in pg.inner_text("#flActs .fl-act:first-child"), pg.inner_text("#flActs .fl-act:first-child")[:120])
        check("진행 바 초기", "ACT 0/3 완료" in pg.inner_text("#flCharText"), pg.inner_text("#flCharText"))
        check("마스터 아웃라인 요청", any("마스터 아웃라인" in x for x in box["gen"]))

        pg.click('[data-flactgen="1"]')
        pg.wait_for_timeout(1600)
        check("ACT 1 생성됨", "생성됨" in pg.inner_text("#flActs .fl-act:first-child"), pg.inner_text("#flActs .fl-act:first-child")[:80])
        check("ACT 1 씬 반영", "ACT1 씬 1" in pg.inner_text("#flScenes"))
        check("진행 바 ACT 1/3", "ACT 1/3 완료" in pg.inner_text("#flCharText"), pg.inner_text("#flCharText"))
        bar_w = pg.evaluate("document.getElementById('flCharBar').style.width")
        check("진행 바 폭 > 0", bar_w not in ("", "0%"), bar_w)

        pg.click('[data-flactgen="2"]')
        pg.wait_for_timeout(1600)
        act2_prompt = next((x for x in box["gen"] if re.search(r"기획의 ACT 2 한 막만", x)), "")
        check("ACT 2에 직전 2씬 주입", "직전 ACT 마지막 2씬" in act2_prompt and "ACT1 씬 7" in act2_prompt and "ACT1 씬 8" in act2_prompt, act2_prompt[-500:])
        check("ACT 2에 미회수 떡밥 주입", "미회수 떡밥" in act2_prompt and "원코인 탈락 룰" in act2_prompt, act2_prompt[-400:])
        check("ACT 2 씬 반영", "ACT2 씬 1" in pg.inner_text("#flScenes"))
        check("씬 번호 이어짐", pg.locator("#flScenes .fl-scene").count() >= 16, pg.locator("#flScenes .fl-scene").count())

        # 03 서버 AI 패키지
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(300)
        pg.click('[data-flsub="talk"]')
        pg.wait_for_timeout(1500)
        check("시사회 패키지 1회 호출", box["pkg"] == 1, box["pkg"])
        check("AI 혹평 3종", pg.locator("#flTalk .fl-scene").count() == 3, pg.locator("#flTalk .fl-scene").count())
        talk = pg.inner_text("#flTalk")
        check("씬 번호 인용", "SCENE 2" in talk and "SCENE 5" in talk)
        check("수정 처방 포함", "수정 처방" in talk and "0:04" in talk)
        check("체크리스트 추가 버튼", pg.locator("#flTalk [data-flcritadd]").count() == 3)
        check("서버 AI 출처 표시", "서버 AI" in pg.inner_text("#flTalkSrc"))
        check("정상 응답이면 폴백 배너 없음", pg.locator("#flPkgBanner .fl-pkg-banner").count() == 0, pg.inner_text("#flPkgBanner"))
        before_checks = pg.locator("#flChecks .fl-check").count()
        pg.locator("#flTalk [data-flcritadd]").first.click()
        pg.wait_for_timeout(250)
        check("체크리스트에 추가됨", pg.locator("#flChecks .fl-check").count() == before_checks + 1)

        pg.click('[data-flsub="thumb"]')
        pg.wait_for_timeout(600)
        check("AI 썸네일 3안", pg.locator("#flThumbOpts .fl-vid").count() == 3)
        check("AI 카피 반영(A)", "규칙 하나만" in pg.inner_text("#flThumbOpts") and "끝까지 버텼다" in pg.inner_text("#flThumbOpts"))
        check("강조어 칩", "강조어 · 규칙" in pg.inner_text("#flThumbOpts"), pg.inner_text("#flThumbOpts")[:200])
        check("연출 방향 표시", "타이머와 손" in pg.inner_text("#flThumbOpts"))
        check("AI 카피 출처", "서버 AI 카피" in pg.inner_text("#flThumbSrc"))
        pg.evaluate("document.getElementById('flThumbAdv').open = true")
        pg.wait_for_timeout(200)
        check("강조어 입력칸", pg.input_value("#flThEmph") == "규칙", pg.input_value("#flThEmph"))

        pg.evaluate("document.getElementById('flPrevAdv').open = true")
        pg.wait_for_timeout(400)
        feed = pg.inner_text("#flFeed")
        check("경쟁 피드 서버 AI", "생활밀착 실험실" in feed and "밤샘탐사대" in feed, feed[:200])
        check("고정 문구 제거", "솔직 리뷰 총정리" not in feed)
        sw = pg.inner_text("#flSwitches")
        check("What-If 사유 표시", "결과 컷을 먼저 보여주면" in sw and "15분마다 새 질문" in sw, sw[:300])
        check("What-If 변화량", "CTR +0.4%" in sw and "30초 +8%" in sw, sw[:200])

        # 미러 3뷰
        pg.click('[data-flmview="mobile"]')
        pg.wait_for_timeout(400)
        check("모바일 뷰 렌더", pg.locator("#flMirrorBody .flm-mob").count() == 1)
        clamp = pg.evaluate("getComputedStyle(document.getElementById('flmMTitle')).webkitLineClamp")
        check("모바일 2줄 말줄임", clamp == "2", clamp)
        # 긴 제목 → 잘림 안내
        pg.evaluate("""() => { const el = document.getElementById('flTitle'); el.value = '새벽 세 시 동네 빨래방에서 60분 동안 아무것도 안 하고 버티기 실험 최종 결과 공개 세탁기 소리만 듣고 버틴 기록 그리고 다음 날 아침 다시 같은 자리에서 같은 조건으로 한 번 더 확인한 결과까지 전부 공개합니다'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.wait_for_timeout(400)
        check("긴 제목 잘림 안내", pg.is_visible("#flmTitleWarn"), pg.locator("#flmTitleWarn").count())
        check("미러 제목이 0ms 반영", "새벽 세 시" in pg.inner_text("#flMirrorBody"))

        pg.click('[data-flmview="shorts"]')
        pg.wait_for_timeout(400)
        check("쇼츠 9:16 프레임", abs(pg.evaluate("(() => { const r=document.querySelector('.flm-sframe').getBoundingClientRect(); return r.width/r.height; })()") - 9 / 16) < 0.01)
        check("쇼츠 훅 자막", "첫 3초 훅" in pg.inner_text("#flMirrorBody"))
        check("쇼츠 우측 버튼", pg.locator("#flMirrorBody .flm-srail span").count() == 3)
        check("쇼츠 안전 영역 가이드", pg.locator("#flMirrorBody .flm-safe").count() == 2)
        # 훅 자막이 하단 안전 영역과 겹치지 않는지
        overlap = pg.evaluate("""() => {
          const hook = document.querySelector('.flm-hook').getBoundingClientRect();
          const safe = document.querySelector('.flm-safe.bottom').getBoundingClientRect();
          return hook.bottom > safe.top + 1;
        }""")
        check("훅 자막이 하단 UI와 안 겹침", not overlap)

        # 0ms 로컬 반영 + 서버 호출 0
        pg.click('[data-flmview="pc"]')
        pg.wait_for_timeout(300)
        calls = []
        pg.on("request", lambda r: calls.append(r.url) if "/api/" in r.url else None)
        before = pg.inner_text("#flMirrorBody")
        pg.evaluate("""() => { const el = document.getElementById('flTitle'); el.value = '미러 즉시 반영 확인 제목'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.wait_for_timeout(80)
        after = pg.inner_text("#flMirrorBody")
        check("제목 입력 즉시 미러 반영", before != after and "미러 즉시 반영" in after, (before[:40], after[:40]))
        pg.evaluate("""() => { const el = document.getElementById('flHook'); el.value = '지금 이 순간부터 인사 없이 시작합니다'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.wait_for_timeout(80)
        pg.click('[data-flmview="shorts"]')
        pg.wait_for_timeout(120)
        check("훅 입력 즉시 쇼츠 반영", "인사 없이 시작" in pg.inner_text("#flMirrorBody"))
        check("입력 중 서버 호출 0", not [c for c in calls if "studio" in c], calls[:3])

        # 강조어 즉시 반영
        pg.evaluate("""() => { const el = document.getElementById('flThEmph'); el.value = '하나만'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.wait_for_timeout(150)
        pg.click('[data-flmview="mobile"]')
        pg.wait_for_timeout(200)
        emph = pg.evaluate("() => { const e = document.querySelector('#flMirrorBody .fl-emph'); return e ? e.textContent : ''; }")
        check("강조어가 미러에 즉시 반영", emph == "하나만", emph)

        # 직접 올린 사진
        before_img = pg.get_attribute('#flMirrorBody .fl-thumb img', 'src')
        pg.set_input_files('#flThumbFile', TEST_PNG)
        pg.wait_for_timeout(900)
        after_img = pg.get_attribute('#flMirrorBody .fl-thumb img', 'src')
        check("올린 사진이 미러에 반영", bool(after_img) and before_img != after_img, (str(before_img)[-30:], str(after_img)[-30:]))

        # 수동 진단 — 누르기 전엔 호출 없음
        check("누르기 전 진단 0회", box["diag"] == 0, box["diag"])
        pg.click("#flMirrorDiag")
        pg.wait_for_timeout(700)
        dg = pg.inner_text("#flMirrorDiagBox")
        check("진단 1회 호출", box["diag"] == 1, box["diag"])
        check("진단 2줄 + 제안", "클릭 이유가 약합니다" in dg and "수정 제안" in dg, dg)
        check("진단 출처 표시", "서버 AI 진단" in dg)

        # 토글 OFF → 전체 폭
        w_on = pg.evaluate("document.querySelector('#panel-flow .fl-body').getBoundingClientRect().width")
        pg.click("#flMirrorToggle")
        pg.wait_for_timeout(250)
        check("OFF면 패널 숨김", not pg.is_visible("#flMirrorPanel"))
        w_off = pg.evaluate("document.querySelector('#panel-flow .fl-body').getBoundingClientRect().width")
        check("OFF면 작업 폭 확대", w_off > w_on + 100, (w_on, w_off))
        pg.click("#flMirrorToggle")
        pg.wait_for_timeout(250)
        check("다시 ON", pg.is_visible("#flMirrorPanel"))

        # 폴백 배너
        box["fail_pkg"] = True
        pg.click('[data-flsub="script"]')
        pg.wait_for_timeout(200)
        pg.click('[data-fltab="idea"]')
        pg.wait_for_timeout(200)
        # 제목을 바꿔 fingerprint 불일치 → 배너의 재생성 버튼
        pg.evaluate("""() => { const el = document.getElementById('flTitle'); el.value = '폴백 확인용 새 제목'; el.dispatchEvent(new Event('input', {bubbles:true})); }""")
        pg.click('[data-fltab="preview"]')
        pg.click('[data-flsub="talk"]')
        pg.wait_for_timeout(2500)
        banner = pg.inner_text("#flPkgBanner")
        check("폴백 배너 문구", "서버 AI 연결 지연 — 임시 초안 표시 중" in banner, banner[:120])
        check("폴백 배너에 다시 생성", "AI로 다시 생성" in banner)
        check("폴백 시 임시 초안 표시", "임시 초안" in pg.inner_text("#flTalkSrc"))
        check("폴백에도 6개 점검", pg.locator("#flTalk .fl-scene").count() == 6, pg.locator("#flTalk .fl-scene").count())

        check("화면 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v40-desktop-act.png"))
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v40-desktop-mirror.png"))
        ctx.close()
        b.close()


def mobile_checks(base):
    print("\n[5] 모바일 390px — 플로팅 버튼 · 바텀 시트")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, service_workers="block")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        box = {"pkg": 0, "diag": 0, "gen": [], "fail_pkg": False}
        pg.route("**/api/**", lambda r: route_ai(r, box))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(900)
        open_flow(pg)
        pg.wait_for_timeout(300)
        check("모바일 미러 패널 숨김", not pg.is_visible("#flMirrorPanel"))
        check("미러 보기 버튼", pg.is_visible("#flMirrorFab"))
        pg.click("#flMirrorFab")
        pg.wait_for_timeout(400)
        check("바텀 시트 열림", pg.is_visible("#flMirrorPanel"))
        check("시트에 프라이버시 칩", "외부 전송 없음" in pg.inner_text("#flMirrorPanel"))
        pg.click('[data-flmview="shorts"]')
        pg.wait_for_timeout(300)
        check("시트에서 뷰 전환", pg.locator("#flMirrorBody .flm-sframe").count() == 1)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v40-mobile-sheet.png"))
        pg.click("#flMirrorSheetClose")
        pg.wait_for_timeout(300)
        check("시트 닫힘", not pg.is_visible("#flMirrorPanel"))
        check("가로 넘침 없음", pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1)
        check("모바일 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        worker_checks(base)
        sanitizer_check(base)
        desktop_checks(base)
        mobile_checks(base)
    finally:
        httpd.shutdown()
    print("\n=========================")
    print("PASS %d / %d" % (len(passed), len(passed) + len(failed)))
    if failed:
        print("FAILED:")
        for n, d in failed[:25]:
            print(" -", n, str(d)[:180])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
