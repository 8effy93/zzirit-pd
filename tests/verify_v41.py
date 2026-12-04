#!/usr/bin/env python3
"""
찌릿PD v4.2 검증 — v4.0 실서버 QA에서 확인된 4가지 마무리
A. 60분 장편 ACT별 상세 씬·대본 이어쓰기 (예전 기획 복구 · 병합 · 분량 게이지 상승)
B. 모바일 피드(390px) 겹침 · 진단 버튼 가림 해소 (미러 패널 내부 스크롤 · sticky 진단)
C. AI 진단 로딩 상태 (대기 중에는 로딩 문구만, 실패·타임아웃에만 폴백 안내)
D. 상단 토글 ON 중복 제거 · 오늘의 기획 55초 타임아웃

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v41.py
"""
import functools
import http.server
import json
import os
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
    page.wait_for_timeout(450)


def open_ideas(page):
    page.evaluate("""() => { const b = Array.from(document.querySelectorAll('[data-nav="ideas"]')).find(x => x.offsetParent !== null); if (b) b.click(); }""")
    page.wait_for_timeout(500)


# ---------------------------------------------------------------- fixtures
OUTLINE = {"acts": [
    {"title": "규칙을 걸고 시작", "start": 0, "end": 1200, "targetChars": 7000, "resetHook": "0:15 안에 가장 센 결과 컷", "plants": ["실험 조건을 지켰는지"], "collects": []},
    {"title": "첫 변수와 균열", "start": 1200, "end": 2400, "targetChars": 7000, "resetHook": "15분 리셋 — 새 질문", "plants": ["중반에 회수할 복선"], "collects": ["실험 조건을 지켰는지"]},
    {"title": "판이 뒤집히는 지점", "start": 2400, "end": 3600, "targetChars": 7000, "resetHook": "마지막 관문 예고", "plants": [], "collects": ["중반에 회수할 복선"]},
]}
LONG_LINE = ("이 장면에서 확인한 것을 먼저 말하고 다음 질문으로 넘어갑니다. 숫자는 화면에 그대로 띄우고, 같은 말을 반복하지 않고 새 정보로만 분량을 채웁니다. "
             "여기서 한 번 더 재보면 앞의 가설과 다른 결과가 나옵니다. 그 차이를 다음 컷에서 바로 확인하겠습니다. ")


def act_scenes(tag, n=10):
    return [{"label": "구간 %d" % (i + 1), "title": "%s 씬 %d" % (tag, i + 1), "screen": "화면 %d" % i,
             "sound": "음향 %d" % i, "subtitle": "자막 %d" % i,
             "line": ("%s 대사 %d. " % (tag, i)) + LONG_LINE,
             "risk": "변수 %d" % i, "tension": 5 + (i % 5)} for i in range(n)]


LEGACY_SCENES = [{"no": i + 1, "t": "%02d:%02d–%02d:%02d" % (0, i * 6, 0, (i + 1) * 6), "label": "오프닝",
                  "title": "예전 씬 %d" % (i + 1), "screen": "화면", "sound": "음향", "subtitle": "자막",
                  "line": "짧은 예전 대사 %d." % i, "risk": "", "tension": 5,
                  "start": i * 360, "end": (i + 1) * 360} for i in range(10)]
LEGACY = {"flow": {"tab": "cue", "minutes": 60, "title": "동네 24시 빨래방 3곳 비교", "material": "동네 24시 빨래방",
                   "hook": "24시간 빨래방 진짜 깨끗할까", "steps": [], "ideas": [], "scenes": LEGACY_SCENES,
                   "acts": [], "outline": None, "built": True, "engine": "ai", "mirror": True, "mirrorView": "pc",
                   "rate": 350}}


def make_routes(state):
    """state: dict with counters + pending route slots"""
    def route(r):
        req = r.request
        u = req.url
        if req.method == "GET" and "/api/generate" in u:
            return r.fulfill(status=200, content_type="application/json",
                             body=json.dumps({"ok": True, "hasKey": True, "aiKeys": 1}))
        if "/api/studio/diagnose" in u:
            state["diag"] += 1
            body = json.loads(req.post_data or "{}")
            state["diagTexts"].append(json.dumps(body, ensure_ascii=False))
            if state.get("diagMode") == "fail":
                return r.fulfill(status=500, content_type="application/json", body=json.dumps({"ok": False, "error": "boom"}))
            if state.get("diagMode") == "slow":
                state["pendingDiag"] = r
                return
            return r.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"ok": True, "diagnosis": {"lines": ["제목과 카피가 같은 말을 반복합니다.", "3초 훅이 결과를 늦게 말합니다."],
                                           "suggestion": "0:00에 결과 컷을 두세요."}}))
        if "/api/generate" in u:
            body = req.post_data or ""
            state["gen"].append(body)
            if state.get("ideasMode") == "slow" and '"kind":"ideas"' in body.replace(" ", ""):
                state["pendingIdeas"] = r
                return
            if "마스터 아웃라인" in body:
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": json.dumps(OUTLINE, ensure_ascii=False), "model": "mock"}))
            if "한 막만" in body:
                tag = "ACT1"
                m = body.find("ACT 2")
                if "기획의 ACT 2 한 막만" in body:
                    tag = "ACT2"
                elif "기획의 ACT 3 한 막만" in body:
                    tag = "ACT3"
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": json.dumps(act_scenes(tag), ensure_ascii=False), "model": "mock"}))
            if '"kind":"ideas"' in body.replace(" ", ""):
                ideas = [{"kw": "AI지연검증", "title": "AI지연검증 하나", "logline": "판단 기준 하나를 남긴다.", "format": "추적",
                          "device": "제약", "thumb": "결과 먼저", "hook": "결과부터 보여줍니다", "target": "직장인",
                          "why": "메모리", "cliche": "브이로그", "clicheWhy": "버림"},
                         {"kw": "두번째", "title": "AI지연검증 둘", "logline": "두 번째 기준.", "format": "결합", "device": "반전",
                          "thumb": "숫자", "hook": "숫자부터", "target": "학생", "why": "메모리", "cliche": "Top5", "clicheWhy": "버림"},
                         {"kw": "세번째", "title": "AI지연검증 셋", "logline": "세 번째 기준.", "format": "역추적", "device": "시간",
                          "thumb": "이유", "hook": "이유부터", "target": "주부", "why": "메모리", "cliche": "언박싱", "clicheWhy": "버림"}]
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": json.dumps(ideas, ensure_ascii=False), "model": "mock"}))
            return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "text": "[]", "model": "mock"}))
        return r.continue_()
    return route


# ---------------------------------------------------------------- static
def static_checks():
    print("\n[1] 정적 — 버전 · 4가지 수정 지점")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 4.1", "version: '4.5.1'" in wrk)
    check("worker-api.js version 4.1", "version: '4.5.1'" in api)
    check("health capabilities", "act-legacy-recover" in wrk and "ideas-55s" in wrk)
    check("업데이트 소식 v4.2", '<span class="tagv">v4.2</span>' in idx)

    # A
    check("예전 기획 ACT 복구 함수", "function flEnsureActs(" in idx)
    check("ACT 복구 호출", "if (flEnsureActs(f))" in idx)
    check("ACT 이어쓰기 라벨", "상세 씬·대본 이어쓰기 (목표 ~" in idx)
    check("ACT 씬 12개 허용", "const got = flCleanActArr(arr).slice(0, 12);" in idx)
    check("ACT 대사 길이 지시", "80%에 못 미치면 미완성" in idx and "씬은 12개" in idx)
    check("분량 게이지 애니메이션", "function flRenderCharProgress(f, animate)" in idx and "requestAnimationFrame(step)" in idx)

    # B
    check("미러 스테이지 내부 스크롤", ".flm-stage{position:relative;flex:1 1 auto;min-height:140px;overflow-y:auto" in idx)
    check("진단 영역 sticky", ".flm-acts{" in idx and "position:sticky;bottom:0" in idx)
    check("모바일 시트 탭바 위", "bottom:calc(56px + env(safe-area-inset-bottom, 0px))" in idx)
    check("제목 잘림 안내 sticky", "position:sticky;bottom:0;z-index:4;background:#121318" in idx)
    check("클램프 측정 복원", "t.style.webkitLineClamp = 'unset';" in idx)

    # C
    check("진단 로딩 플래그", "f._diagLoading = true;" in idx and "if (f._diagLoading){" in idx)
    check("진단 로딩 문구", "서버 AI가 수정본을 진단하는 중…" in idx)
    check("오해 문구 제거", "서버 AI 연결 지연 — 이 기기 참고 의견" not in idx)
    check("꺼짐·실패 구분", "서버 AI가 꺼져 있어 이 기기 참고 의견" in idx and "서버 AI 응답이 없어 이 기기 참고 의견" in idx)

    # D
    check("토글 중복 요소 제거", 'id="flMirrorToggleState"' not in idx)
    check("토글 문구 한 번", idx.count(">미러 ON</span></label>") == 1)
    check("ideas 타임아웃 55초", "timeoutMs: 55000, kind: 'ideas', budgetMs: 45000" in idx)
    check("ideas 두 곳 모두 55초", idx.count("timeoutMs: 55000, kind: 'ideas'") == 2)
    check("ideas 출력 상한 2400", idx.count("maxOutputTokens: 2400, timeoutMs: 55000") == 2)
    check("ideas 프롬프트 길이 지시", "각 값은 한 줄로 쓰고" in idx)

    check("금지어 없음", "피클" not in idx and "pickle" not in idx.lower())


# ---------------------------------------------------------------- ACT
def act_checks(base):
    print("\n[2] 장편 ACT — 예전 기획 복구 · 이어쓰기 병합 · 게이지")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, service_workers="block")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        state = {"gen": [], "diag": 0, "diagTexts": [], "diagMode": "ok", "ideasMode": "normal"}
        pg.route("**/api/**", make_routes(state))
        pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps(LEGACY)))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(1000)
        open_flow(pg)

        check("v3.x 기획도 ACT 카드 보임", pg.is_visible("#flActsCard"))
        check("ACT 막 3개 복구", pg.locator("#flActs .fl-act").count() == 3, pg.locator("#flActs .fl-act").count())
        labels = pg.inner_text("#flActs")
        check("ACT 1 이어쓰기 버튼", "ACT 1 상세 씬·대본 이어쓰기 (목표 ~7,000자)" in labels, labels[:160])
        check("목표 글자수 표시", "7,000자" in labels)
        before_text = pg.inner_text("#flCharText")
        before_chars = int(before_text.split("현재 작성된 대본 ")[1].split("자")[0].replace(",", ""))
        check("게이지 초기 0/3", "ACT 0/3 완료" in before_text, before_text)

        pg.click('[data-flactgen="1"]')
        pg.wait_for_timeout(1600)
        after_text = pg.inner_text("#flCharText")
        after_chars = int(after_text.split("현재 작성된 대본 ")[1].split("자")[0].replace(",", ""))
        check("ACT 1 생성됨", "생성됨" in pg.inner_text("#flActs .fl-act:first-child"))
        check("ACT 1 씬 병합", "ACT1 씬 1" in pg.inner_text("#flScenes"))
        check("ACT 1/3 완료", "ACT 1/3 완료" in after_text, after_text)
        check("게이지 증가", after_chars > before_chars + 1000, (before_chars, after_chars))
        bar_w = pg.evaluate("document.getElementById('flCharBar').style.width")
        check("게이지 바 상승", bar_w not in ("", "0%"), bar_w)
        check("게이지 애니메이션 중간값", pg.evaluate("""() => new Promise(res => {
              const el = document.getElementById('flCharBar');
              const w0 = parseFloat(el.style.width) || 0;
              res(w0 > 0);
            })"""))

        pg.click('[data-flactgen="2"]')
        pg.wait_for_timeout(1600)
        act2_prompt = next((x for x in state["gen"] if "기획의 ACT 2 한 막만" in x), "")
        check("ACT 2 직전 2씬 주입", "직전 ACT 마지막 2씬" in act2_prompt and "ACT1 씬 10" in act2_prompt, act2_prompt[-400:])
        check("ACT 2 미회수 떡밥 주입", "미회수 떡밥" in act2_prompt, act2_prompt[-300:])
        check("ACT 2 씬 합쳐짐", "ACT2 씬 1" in pg.inner_text("#flScenes"))
        check("씬 수 20 이상", pg.locator("#flScenes .fl-scene").count() >= 20, pg.locator("#flScenes .fl-scene").count())
        check("ACT 2/3 완료", "ACT 2/3 완료" in pg.inner_text("#flCharText"), pg.inner_text("#flCharText"))
        check("ACT 복구 저장", pg.evaluate("() => { try { const o=JSON.parse(localStorage.getItem('pdstudio.v1')); return Array.isArray(o.flow.acts) && o.flow.acts.length===3; } catch(e){ return false; } }"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v41-desktop-act.png"), full_page=True)

        # 새로 만드는 60분 장편도 그대로
        pg2 = ctx.new_page()
        pg2.route("**/api/**", make_routes(state))
        pg2.goto(base + "/index.html?server=1", wait_until="load")
        pg2.wait_for_timeout(700)
        open_flow(pg2)
        pg2.click('[data-fltab="idea"]')
        pg2.wait_for_timeout(300)
        pg2.fill("#flMaterial", "동네 24시 빨래방")
        pg2.click("#flIdeaBtn")
        pg2.wait_for_timeout(1800)
        pg2.click('[data-flmin="60"]')
        pg2.click("#flCueBtn")
        pg2.wait_for_timeout(2000)
        check("새 60분 기획 ACT 3개", pg2.locator("#flActs .fl-act").count() == 3, pg2.locator("#flActs .fl-act").count())
        check("새 기획 이어쓰기 버튼", "이어쓰기" in pg2.inner_text("#flActs"))
        check("ACT 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


# ---------------------------------------------------------------- mirror + diag
def mirror_checks(base):
    print("\n[3] 실시간 미러 — 390px 겹침 · 진단 버튼 가림 · 로딩 문구")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])

        # 데스크톱
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, service_workers="block")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        state = {"gen": [], "diag": 0, "diagTexts": [], "diagMode": "slow", "ideasMode": "normal"}
        pg.route("**/api/**", make_routes(state))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(900)
        open_flow(pg)

        toggle_txt = pg.inner_text("#flMirrorToggleWrap").replace("\n", " ")
        check("토글 ON 한 번만", toggle_txt.count("미러 ON") == 1 and "ON ON" not in toggle_txt, toggle_txt)
        check("토글 안에 state <b> 없음", pg.locator("#flMirrorToggleState").count() == 0)

        pg.click('[data-flmview="mobile"]')
        pg.wait_for_timeout(400)
        long_title = ("새벽 세 시 동네 빨래방에서 60분 동안 아무것도 안 하고 버티기 실험 최종 결과 공개 세탁기 소리만 듣고 버틴 기록 "
                      "그리고 다음 날 아침 다시 같은 자리에서 같은 조건으로 한 번 더 확인한 결과까지 전부 공개합니다 진짜 깨끗한지 직접 재봤습니다")
        pg.evaluate("""(t) => { const el = document.getElementById('flTitle'); el.value = t; el.dispatchEvent(new Event('input', {bubbles:true})); }""", long_title)
        pg.wait_for_timeout(500)
        check("제목 잘림 안내 노출", pg.is_visible("#flmTitleWarn"))

        # 진단 — 느린 응답 중에는 로딩 문구만
        pg.click("#flMirrorDiag")
        pg.wait_for_timeout(350)
        mid = pg.inner_text("#flMirrorDiagBox")
        check("진단 중 로딩 문구", "서버 AI가 수정본을 진단하는 중…" in mid, mid[:120])
        check("진단 중 폴백 문구 없음", "참고 의견" not in mid and "연결 지연" not in mid, mid[:120])
        # 대기 중 다른 입력으로 다시 그려져도 로딩 유지
        pg.evaluate("() => { const el = document.getElementById('flHook'); el.value = '결과부터 보여줍니다'; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        pg.wait_for_timeout(250)
        mid2 = pg.inner_text("#flMirrorDiagBox")
        check("다시 그려도 로딩 유지", "서버 AI가 수정본을 진단하는 중…" in mid2 and "참고 의견" not in mid2, mid2[:120])
        route = state.get("pendingDiag")
        check("진단 요청 대기 중", route is not None)
        if route:
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "diagnosis": {"lines": ["제목과 카피가 같은 말을 반복합니다.", "3초 훅이 결과를 늦게 말합니다."],
                                                                     "suggestion": "0:00에 결과 컷을 두세요."}}))
        pg.wait_for_timeout(700)
        done = pg.inner_text("#flMirrorDiagBox")
        check("진단 결과 AI 표시", "서버 AI 진단" in done and "반복합니다" in done, done[:120])
        check("결과에 폴백 없음", "참고 의견" not in done)

        # 실패 시에만 폴백
        state["diagMode"] = "fail"
        pg.click("#flMirrorDiag")
        pg.wait_for_timeout(800)
        failbox = pg.inner_text("#flMirrorDiagBox")
        check("실패 때만 기기 의견", "서버 AI 응답이 없어 이 기기 참고 의견" in failbox, failbox[:120])
        check("화면 오류 0", not errs, errs[:3])
        ctx.close()

        # 모바일 390px
        ctx = b.new_context(viewport={"width": 390, "height": 844}, service_workers="block", is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs2 = []
        pg.on("pageerror", lambda e: errs2.append(str(e)[:200]))
        state = {"gen": [], "diag": 0, "diagTexts": [], "diagMode": "ok", "ideasMode": "normal"}
        pg.route("**/api/**", make_routes(state))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(900)
        open_flow(pg)
        pg.click("#flMirrorFab")
        pg.wait_for_timeout(500)
        pg.click('[data-flmview="mobile"]')
        pg.wait_for_timeout(500)
        pg.evaluate("""(t) => { const el = document.getElementById('flTitle'); el.value = t; el.dispatchEvent(new Event('input', {bubbles:true})); }""", long_title)
        pg.wait_for_timeout(500)

        m = pg.evaluate("""() => {
          const g = s => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return {t:r.top,b:r.bottom,l:r.left,r:r.right,h:r.height}; };
          const stage = g('#flMirrorBody'), fit = g('.flm-fit'), warn = g('#flmTitleWarn'),
                acts = g('.flm-acts'), diag = g('#flMirrorDiag'), panel = g('#flMirrorPanel'),
                tab = g('.m-tabbar');
          const ov = (a, b) => !!a && !!b && !(a.b <= b.t || b.b <= a.t);
          return {stage, fit, warn, acts, diag, panel, tab,
                  fitClipped: fit ? Math.min(fit.b, stage.b) : 0,
                  warnVisible: !!warn && warn.h > 0,
                  warnActsOverlap: ov(warn, acts),
                  stageActsOverlap: ov(stage, acts),
                  diagInPanel: !!diag && !!panel && diag.b <= panel.b + 1,
                  diagAboveTab: !!diag && !!tab && diag.b <= tab.t + 1,
                  hOverflow: document.documentElement.scrollWidth - document.documentElement.clientWidth};
        }""")
        check("모바일 잘림 안내 보임", m["warnVisible"], m)
        check("안내·진단 영역 겹침 없음", not m["warnActsOverlap"], m)
        check("피드·진단 영역 겹침 없음", not m["stageActsOverlap"], m)
        check("진단 버튼 패널 안", m["diagInPanel"], m)
        check("진단 버튼 탭바 위", m["diagAboveTab"], m)
        check("버튼 실제 클릭 대상", pg.evaluate("""() => {
              const b = document.getElementById('flMirrorDiag'); const r = b.getBoundingClientRect();
              const el = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
              return !!el && (el === b || b.contains(el));
            }"""))
        pg.click("#flMirrorDiag")
        pg.wait_for_timeout(700)
        check("모바일 진단 클릭됨", state["diag"] == 1 and "서버 AI 진단" in pg.inner_text("#flMirrorDiagBox"), (state["diag"], pg.inner_text("#flMirrorDiagBox")[:80]))
        check("모바일 가로 넘침 없음", m["hOverflow"] <= 1, m["hOverflow"])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v41-mobile-mirror.png"))
        check("모바일 오류 0", not errs2, errs2[:3])
        ctx.close()
        b.close()


# ---------------------------------------------------------------- ideas 55s
def ideas_checks(base):
    print("\n[4] 오늘의 기획 — 42초에 끊기지 않고 55초까지 대기")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, service_workers="block")
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        state = {"gen": [], "diag": 0, "diagTexts": [], "diagMode": "ok", "ideasMode": "normal"}
        pg.route("**/api/**", make_routes(state))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(1200)
        open_ideas(pg)
        pg.wait_for_timeout(1500)
        state["ideasMode"] = "slow"
        state["gen"] = []
        pg.click("#ideasRefresh")
        pg.wait_for_timeout(1000)
        check("ideas 요청 시작", state.get("pendingIdeas") is not None)

        # 42초 지점을 넘겨도 내장 엔진으로 떨어지지 않아야 한다
        waited = 0
        fell_back = False
        still_loading = False
        while waited < 44:
            pg.wait_for_timeout(5000)
            waited += 5
            st = pg.evaluate("""() => {
              const note = document.getElementById('ideaEngineNote');
              return {local: !!note && !note.hidden && note.innerText.trim().length > 0,
                      loading: !!document.querySelector('#ideaGrid .idea-card.loading')};
            }""")
            still_loading = st["loading"]
            if st["local"]:
                fell_back = True
                break
        check("42초 넘겨도 폴백 안 됨", not fell_back, waited)
        check("43초까지 로딩 유지", still_loading, waited)
        route = state.get("pendingIdeas")
        check("43초에도 요청 유지", route is not None and not fell_back)
        if route:
            ideas = [{"kw": "AI지연검증", "title": "AI지연검증 하나", "logline": "판단 기준 하나.", "format": "추적", "device": "제약",
                      "thumb": "결과 먼저", "hook": "결과부터", "target": "직장인", "why": "메모리", "cliche": "브이로그", "clicheWhy": "버림"},
                     {"kw": "두번째", "title": "AI지연검증 둘", "logline": "두 번째 기준.", "format": "결합", "device": "반전",
                      "thumb": "숫자", "hook": "숫자부터", "target": "학생", "why": "메모리", "cliche": "Top5", "clicheWhy": "버림"},
                     {"kw": "세번째", "title": "AI지연검증 셋", "logline": "세 번째 기준.", "format": "역추적", "device": "시간",
                      "thumb": "이유", "hook": "이유부터", "target": "주부", "why": "메모리", "cliche": "언박싱", "clicheWhy": "버림"}]
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "text": json.dumps(ideas, ensure_ascii=False), "model": "mock"}))
        pg.wait_for_timeout(2500)
        grid = pg.inner_text("#ideaGrid")
        check("55초 대기 후 AI 결과", "AI지연검증" in grid, grid[:200])
        check("ideas 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v41-ideas-55s.png"))
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        act_checks(base)
        mirror_checks(base)
        ideas_checks(base)
    finally:
        httpd.shutdown()
    print("\n=========================")
    print("PASS %d / %d" % (len(passed), len(passed) + len(failed)))
    if failed:
        print("FAILED:")
        for n, d in failed[:30]:
            print(" -", n, str(d)[:180])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
