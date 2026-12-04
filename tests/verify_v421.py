#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.2.1 QA 패치 검증 — 실서버 QA 4건
A. #ideas AI 응답 파싱(코드블록·앞뒤 설명·\' 이스케이프·잘린 응답·객체 래퍼)
B. 02 ACT 이어쓰기 마크다운 표 누출 차단(프롬프트·파서·후처리)
C. 설정/업데이트 소식 모달 불투명 배경(백드롭 rgba·blur·컨테이너 #12121a)
D. 업데이트 소식 v4.1·v4.0 요약(제목 목록 흐름)
E. 보존: 금칙어 0건 · sw 캐시 4.2.1 · 기존 버전/기능 유지

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v421.py
"""
import functools
import http.server
import json
import os
import socketserver
import threading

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


TRICKY_IDEAS = """```json
여기 오늘의 3안입니다. 조건을 반영했습니다.
[
 {"kw": "냉장고", "title": "냉장고 비우기 14일", "logline": "비움의 기록", "clicheWhy": "그냥 \\'비움\\'이라는 말은 식상함"},
 {"kw": "아침", "title": "아침 30분의 길이", "logline": "아침의 길이"},
 {"kw": "폰", "title": "폰 없이 보낸 하루", "logline": "조용한 하루"},
]
## 버린 접근
| 기존 클리셰 | 폐기 이유 |
|---|---|
| 생활비 절약 | 이미 포화 |
"""


def static_checks():
    print("\n[1] 정적 — 파싱·표 차단·모달·버전 목록·보존")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3 유지", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3 유지", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 4.2", "version: '4.5.1'" in wrk)
    check("worker-api.js version 4.2", "version: '4.5.1'" in api)

    # A. JSON 파싱
    check("worker 방어 파서", all(x in api for x in ["function repairJsonText", "function jsonSlices", "function parseJsonLoose", "function jsonItems"]))
    check("JSON 모드 400 시 기존 방식 재시도", "res.status === 400 && opts.json" in api and "res = await send(false)" in api)
    check("worker parseIdeaItems가 방어 파서 사용", "jsonItems(parseJsonLoose(text))" in api)
    check("client 방어 파서", all(x in idx for x in ["function repairJsonText", "function jsonSlices", "function parseJsonLoose", "function jsonItems"]))
    check("client parseIdeaJson가 방어 파서 사용", "jsonItems(parseJsonLoose(text))" in idx)
    check("client flParseJsonArr가 방어 파서 사용", "jsonItems(parseJsonLoose(text))" in idx)
    check("responseMimeType application/json (worker)", "responseMimeType: 'application/json'" in api and "responseMimeType: 'application/json'" in wrk)
    check("JSON 모드는 요청할 때만(호환)", "useJson ? { responseMimeType: 'application/json' } : {}" in api)
    check("kind=ideas → JSON 모드", "body.json === true || kind === 'ideas'" in api)
    check("client json 플래그 전송", "json: o.json === true" in idx)
    check("#ideas 요청 json:true", "kind: 'ideas', budgetMs: 45000, json: true" in idx)

    # B. ACT 표 누출
    check("ACT 프롬프트 표 금지", "마크다운 표(| 기존 클리셰 | 폐기 이유 |" in idx and "비교 및 폐기 사유" in idx)
    check("client flStripMdTables", "function flStripMdTables" in idx)
    check("ACT 씬 후처리 stripTables", "flStripMdTables(String((x && x.line)" in idx)
    check("ACT 요청 stripTables:true", "kind: 'script', budgetMs: 100000, stripTables: true" in idx)
    check("worker 표 후처리", "function stripMdTables" in api and "function cleanJsonTableFields" in api)
    check("worker stripTables 적용", "body.stripTables === true" in api and "cleanJsonTableFields(text)" in api)

    # C. 모달
    check("백드롭 rgba(0,0,0,.88)", "background:rgba(0,0,0,.88)" in idx)
    check("백드롭 blur(12px)", "backdrop-filter:blur(12px)" in idx)
    check("모달 컨테이너 #12121a", "--modal-bg:#12121a" in idx and "background:var(--modal-bg,#12121a)" in idx)
    check("라이트 테마 모달 흰 배경", 'html[data-theme="light"]{' in idx and "--modal-bg:#FFFFFF" in idx)

    # D. 버전 목록
    news_head = idx[idx.find('id="newsTitle"'): idx.find('id="newsTitle"') + 6000]
    i42, i41, i40, i39 = news_head.find("v4.2 —"), news_head.find("v4.1 —"), news_head.find("v4.0 —"), news_head.find("v3.9 —")
    check("소식 요약 순서 v4.2 < v4.1 < v4.0 < v3.9", 0 <= i42 < i41 < i40 < i39, (i42, i41, i40, i39))
    check("v4.1 요약에 ACT 이어쓰기·55초", "ACT" in news_head[i41:i40] and "55초" in news_head[i41:i40])
    check("v4.0 요약에 서버 AI·2단계 ACT·3종 미러", "서버 AI" in news_head[i40:i39] and "2단계 ACT" in news_head[i40:i39] and "3종 미러" in news_head[i40:i39])
    check("v4.1 본문 블록", '<span class="tagv">v4.1</span>' in idx)
    check("v4.0 본문 블록", '<span class="tagv">v4.0</span>' in idx)
    check("4.2.1 QA 패치 안내", "4.2.1 QA 패치" in idx)

    # E. 보존
    check("피클/pickle 0건", "피클" not in idx and "pickle" not in idx.lower())
    check("YOUTUBE_API_KEY 화면 0건", "YOUTUBE_API_KEY" not in idx)
    check("공통 모달 8개 동일 클래스", idx.count('class="modal-back"') >= 8)
    check("health capability json-mode", "json-mode" in api and "json-mode" in wrk)
    check("health capability json-mode-fallback", "json-mode-fallback" in api and "json-mode-fallback" in wrk)
    check("health capability act-table-guard", "act-table-guard" in api)

    # E. 장편 180분 상한
    check("길이 입력 max=180", 'id="flMinCustom" type="number" min="1" max="180"' in idx)
    check("120·180분 선택 칩", 'data-flmin="120">120분' in idx and 'data-flmin="180">180분 최대' in idx)
    check("180분 안내 문구", 'id="flMinNote"' in idx and "최대 180분(3시간)" in idx)
    check("입력값 180분 클램프", "Math.min(180, Number(t.value) || 60)" in idx)
    check("02 안내에 20~180분", "20~180분(최대 3시간)" in idx)
    check("시사회 길이 입력 max=180", 'id="s-len" name="minutes" type="number" min="1" max="180"' in idx)
    check("v4.0 소식에 20~180분", "20~180분(최대 180분·3시간)" in idx and "2단계 ACT 분할 엔진" in idx)
    check("v4.0 본문에 최대 9막", "최대 9막" in idx)


def parser_checks(base):
    print("\n[2] 브라우저 — 방어 파서 단위 검증")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(800)
        tricky = TRICKY_IDEAS
        out = pg.evaluate("""(tricky) => {
          const T = window.ZZIRIT.jsonTools;
          const ideas = T.parseIdeas(tricky);
          const wrapped = T.parseIdeas('설명입니다. {"ideas": [{"title":"객체 래퍼 1"},{"title":"객체 래퍼 2"}]} 끝.');
          const truncated = T.parseArr('[{"title":"첫째","line":"가"},{"title":"둘째","line":"나"},{"title":"셋째","li');
          const table = "씬 대사입니다.\\n| 기존 클리셰 | 폐기 이유 |\\n|---|---|\\n| 통념 | 근거 없음 |\\n마지막 대사.";
          const f = {material:'x', minutes:60, acts:[], scenes:[]};
          const act = {n:1, start:0, end:900};
          const scenes = T.actScenes(f, act, [{title:'01 씬', line:table, screen:'화면 | 표', sound:'음향', subtitle:'자막', risk:'', tension:5}]);
          return {
            ideas: ideas ? ideas.map(x => x.title) : null,
            wrapped: wrapped ? wrapped.map(x => x.title) : null,
            truncated: truncated ? truncated.length : null,
            strip: T.stripTables(table),
            line: scenes[0].line,
            singlePipe: T.stripTables('화면 | 표')
          };
        }""", tricky)
        check("코드블록+부연+\\' 이스케이프 → 3안", out["ideas"] and len(out["ideas"]) == 3, out["ideas"])
        check("이스케이프된 따옴표 값 보존", out["ideas"] and out["ideas"][0] == "냉장고 비우기 14일", out["ideas"])
        check("객체 래퍼 {\"ideas\":[…]} 인식", out["wrapped"] and len(out["wrapped"]) == 2, out["wrapped"])
        check("잘린 배열에서 완성 항목 복구", out["truncated"] and out["truncated"] >= 2, out["truncated"])
        check("표 블록 제거", "|" not in out["strip"] and "씬 대사입니다." in out["strip"] and "마지막 대사." in out["strip"], out["strip"])
        check("씬 대사에서 표 제거", "|" not in out["line"] and "씬 대사입니다." in out["line"], out["line"])
        check("한 줄 안의 단일 파이프는 보존", out["singlePipe"] == "화면 | 표", out["singlePipe"])
        b.close()


def ideas_flow_check(base):
    print("\n[3] 브라우저 — #ideas 다시 뽑기 실제 흐름(모의 서버 응답)")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1400, "height": 950}, locale="ko-KR")
        pg = ctx.new_page()
        payloads = []

        def route(r):
            u = r.request.url
            if "/api/generate" in u:
                if r.request.method == "GET":
                    return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "hasKey": True}))
                try:
                    payloads.append(json.loads(r.request.post_data or "{}"))
                except Exception:
                    payloads.append({})
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": TRICKY_IDEAS, "model": "mock",
                                                  "avoidedAngles": 0, "dedupe": {}}, ensure_ascii=False))
            return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))

        pg.route("**/api/**", route)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(1000)
        pg.evaluate("localStorage.removeItem('zziritpd.ideas.v1')")
        pg.reload(wait_until="load")
        pg.wait_for_timeout(1000)
        pg.click('[data-nav="ideas"]')
        grid = ""
        for _ in range(24):
            pg.wait_for_timeout(500)
            grid = pg.inner_text("#ideaGrid")
            if "냉장고 비우기 14일" in grid:
                break
        check("AI 응답이 폴백 없이 3안으로 표시", all(t in grid for t in ["냉장고 비우기 14일", "아침 30분의 길이", "폰 없이 보낸 하루"]), grid[:200])
        note = pg.inner_text("#ideaEngineNote")
        check("내장 엔진 폴백 배지 없음", "내장" not in note and "형식을 읽지" not in grid, note)
        check("ideas 요청에 kind=ideas·json=true", any(x.get("kind") == "ideas" and x.get("json") is True for x in payloads), payloads[:2])
        check("#ideas 화면 콘솔 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v421-ideas-parsed.png"))
        ctx.close()
        b.close()


def modal_check(base):
    print("\n[4] 브라우저 — 설정·업데이트 소식 모달 배경/버전 목록")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR")
        pg = ctx.new_page()
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(900)
        pg.click('button[aria-label="설정"]')
        pg.wait_for_timeout(500)
        css = pg.evaluate("""() => {
          const m = document.getElementById('settingsModal');
          const c = m.querySelector('.modal');
          const s = getComputedStyle(m), cs = getComputedStyle(c);
          return { bg: s.backgroundColor, blur: s.backdropFilter || s.webkitBackdropFilter, box: cs.backgroundColor };
        }""")
        check("설정 모달 백드롭 불투명", css["bg"] == "rgba(0, 0, 0, 0.88)", css)
        check("설정 모달 blur 12px", "blur(12px)" in (css["blur"] or ""), css)
        check("설정 모달 본문 불투명 #12121a", css["box"] == "rgb(18, 18, 26)", css)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v421-modal-settings.png"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(400)
        pg.click('.foot-links [data-news]')
        pg.wait_for_timeout(600)
        news = pg.inner_text("#newsModal")
        heads = pg.evaluate("""() => Array.from(document.querySelectorAll('#newsModal .news-block h3')).map(h => h.innerText.split('\\n')[0])""")
        order = [h for h in heads]
        def idx_of(tag):
            for i, h in enumerate(order):
                if tag in h:
                    return i
            return -1
        i42, i41, i40, i39 = idx_of("v4.2"), idx_of("v4.1"), idx_of("v4.0"), idx_of("v3.9")
        check("소식 목록 v4.2→v4.1→v4.0→v3.9", 0 <= i42 < i41 < i40 < i39, order[:6])
        check("v4.1 내용 보임(ACT 이어쓰기)", "ACT" in news and "이어쓰기" in news)
        check("v4.0 내용 보임(서버 AI·2단계 ACT)", "2단계 ACT" in news and "3종 미러" in news)
        check("QA 패치 안내 보임", "4.2.1 QA 패치" in news)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v421-modal-news.png"))
        ctx.close()
        b.close()


ACT_SCENES = []
for _i in range(1, 13):
    _line = "씬 %d 대사입니다. 자연스러운 구어체 대사입니다." % _i
    if _i == 1:
        _line = "씬 1 대사입니다.\n| 기존 클리셰 | 폐기 이유 |\n|---|---|\n| 통념 | 근거 없음 |\n마지막 실제 대사."
    ACT_SCENES.append({"label": "도입 %d" % _i, "title": "씬 %d" % _i, "screen": "화면", "sound": "음향",
                       "subtitle": "자막", "line": _line, "risk": "", "tension": 5})
ACT_FLOW = {
    "material": "테스트 주제", "title": "테스트 장편", "minutes": 60, "tone": "docu", "built": True,
    "scenes": [{"no": 1, "t": "0:00–2:00", "label": "도입", "title": "시작", "screen": "화면", "sound": "음향",
                "subtitle": "자막", "line": "첫 대사", "start": 0, "end": 120},
               {"no": 2, "t": "2:00–4:00", "label": "전개", "title": "이어짐", "screen": "화면", "sound": "음향",
                "subtitle": "자막", "line": "둘째 대사", "start": 120, "end": 240}],
    "selected": -1, "tab": "cue", "sub": "script",
    "acts": [{"n": 1, "start": 0, "end": 900, "title": "1막 시작", "status": "", "targetChars": 7000, "scenes": []},
             {"n": 2, "start": 900, "end": 1800, "title": "2막 전개", "status": "", "targetChars": 7000, "scenes": []},
             {"n": 3, "start": 1800, "end": 2700, "title": "3막 결말", "status": "", "targetChars": 7000, "scenes": []}],
    "outline": {"acts": [{"n": 1, "start": 0, "end": 900, "title": "1막 시작"},
                          {"n": 2, "start": 900, "end": 1800, "title": "2막 전개"},
                          {"n": 3, "start": 1800, "end": 2700, "title": "3막 결말"}]},
}


def act_flow_check(base):
    print("\n[5] 브라우저 — 02 ACT 이어쓰기 표 누출 차단(모의 서버 응답)")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        ctx.add_init_script("localStorage.setItem('pdstudio.v1', JSON.stringify({flow: %s}));" % json.dumps(ACT_FLOW, ensure_ascii=False))
        pg = ctx.new_page()
        payloads = []

        def route(r):
            u = r.request.url
            if "/api/generate" in u:
                if r.request.method == "GET":
                    return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "hasKey": True}))
                try:
                    payloads.append(json.loads(r.request.post_data or "{}"))
                except Exception:
                    payloads.append({})
                body = {"ok": True, "text": json.dumps(ACT_SCENES, ensure_ascii=False), "model": "mock",
                        "avoidedAngles": 0, "dedupe": {}}
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(body, ensure_ascii=False))
            return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))

        pg.route("**/api/**", route)
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(1100)
        pg.click('.ztab[data-tab="workspace"]')
        pg.wait_for_timeout(600)
        pg.click('#panel-flow .fl-tab[data-fltab="cue"]')
        pg.wait_for_timeout(800)
        check("ACT 이어쓰기 버튼 표시", pg.is_visible('[data-flactgen="1"]'))
        pg.click('[data-flactgen="1"]')
        txt = ""
        for _ in range(30):
            pg.wait_for_timeout(500)
            txt = pg.inner_text("#flScenes")
            if "마지막 실제 대사" in txt:
                break
        check("ACT 씬이 순서표에 합쳐짐", "마지막 실제 대사" in txt and "씬 2 대사입니다" in txt, txt[:120])
        check("ACT 대사에 마크다운 표 0건", "|" not in txt and "---|---" not in txt, txt[:200])
        check("ACT 요청에 stripTables=true", any(x.get("stripTables") is True for x in payloads), payloads[:2])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v421-act-table-clean.png"))
        ctx.close()
        b.close()


def minutes_limit_check(base):
    print("\n[6] 브라우저 — 장편 20~180분 상한 UI")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        ctx.add_init_script("localStorage.setItem('pdstudio.v1', JSON.stringify({flow:{title:'테스트 장편', material:'테스트', minutes:60, tab:'idea', ideas:[{title:'테스트 장편'}]}}));")
        pg = ctx.new_page()
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1000)
        pg.click('.ztab[data-tab="workspace"]')
        pg.wait_for_timeout(500)
        pg.click('#panel-flow .fl-tab[data-fltab="idea"]')
        pg.wait_for_timeout(500)
        check("길이 선택 줄 표시", pg.is_visible("#flMins"))
        check("최대 180분 안내 표시", pg.is_visible("#flMinNote") and "최대 180분" in pg.inner_text("#flMinNote"))
        pg.click('[data-flmin="180"]')
        pg.wait_for_timeout(400)
        check("180분 칩 선택", pg.input_value("#flMinCustom") == "180")
        pg.fill("#flMinCustom", "181")
        pg.dispatch_event("#flMinCustom", "change")
        pg.wait_for_timeout(400)
        check("직접 입력 181 → 180 클램프", pg.input_value("#flMinCustom") == "180")
        check("120·180분 칩 표시", pg.is_visible('[data-flmin="120"]') and pg.is_visible('[data-flmin="180"]'))
        pg.click("#flCueBtn")
        pg.wait_for_timeout(2200)
        pg.click('#panel-flow .fl-tab[data-fltab="cue"]')
        pg.wait_for_timeout(700)
        check("180분 → ACT 9개", pg.locator("#flActs .fl-act").count() == 9, pg.locator("#flActs .fl-act").count())
        times = pg.eval_on_selector_all("#flActs .fl-act-tc", "els => els.map(e => e.innerText)")
        check("마지막 막이 2:40–3:00", bool(times) and times[-1].endswith("3:00:00"), times[-2:])
        check("목표 대본 63,000자", "63,000" in pg.inner_text("#flCharText"), pg.inner_text("#flCharText"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v421-minutes-180.png"))
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        parser_checks(base)
        ideas_flow_check(base)
        modal_check(base)
        act_flow_check(base)
        minutes_limit_check(base)
    finally:
        httpd.shutdown()
    print("\n============================================================")
    print("결과: %d 통과 / %d 실패" % (len(passed), len(failed)))
    if failed:
        print("\n실패 목록")
        for n, d in failed[:30]:
            print(" - FAIL", n, str(d)[:200])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
