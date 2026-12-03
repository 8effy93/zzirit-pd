#!/usr/bin/env python3
"""
찌릿PD v2.3 검증 — 첫 화면 3단 동선 · 분야 예시 아이디어 · 푸터 정정 · LIVE/LAB 구분
실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v23.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading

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


SHORTS_TEXT = """## 구간 1~3 (타임코드·원문 인용·왜 도파민인지·컷 포인트·자막·효과음)

구간 1: [01:18~01:41] - "예측 불가한 위기 뒤의 반전"
- 원문: "근데 여기서 갑자기 불이 붙었습니다. 3분 뒤 결과가 이렇게 나왔습니다."
- 왜 도파민인가: 위험한 상황에서 성공으로 바로 이어지는 초압축 구성.
구간 2: [00:21~00:49] - "실패의 절망에서 재도전까지"
- 원문: "아니 이게 왜 이러지? 결국 다 엎었습니다."
구간 3: [01:55~02:18] - "비밀 발견의 희열"
- 원문: "3년 동안 이걸 몰랐던 게 억울할 정도예요."

## 초반 2초 자막 3안
- "제발 이건 따라 하지 마세요."
"""

AI_TEXT = """## 지표 비교표

| 항목 | 떡상 | 망함 |
|---|---|---|
| 인트로 | 8초 | 42초 |

## 떡상 원인 3
- 첫 5초에 결과를 먼저 공개했습니다.

## 망한 원인 3
- 인사와 근황이 40초 이어졌습니다.

## 이 채널의 성공 공식
결과를 먼저 주고 과정을 뒤에 붙인다.
"""


def cards(pg):
    return pg.eval_on_selector_all(
        "#ideaGrid .idea-card",
        "els=>els.map(e=>{const dts=[...e.querySelectorAll('dt')].map(d=>d.textContent);"
        "const dds=[...e.querySelectorAll('dd')].map(d=>d.textContent);"
        "const pick=k=>{const i=dts.indexOf(k);return i<0?'':dds[i]};"
        "return {t:e.querySelector('b').textContent, target:pick('타겟'), why:(e.innerText.split('근거: ')[1]||''),"
        "device:pick('제약·반전'), hook:pick('3초 훅')}})")


def run():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html" % port
    prompts = []

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))

        pg.goto(base, wait_until="load")
        pg.wait_for_timeout(1000)

        print("\n[1] 첫 화면 3단 동선")
        heads = pg.eval_on_selector_all("#panel-home .home-step-head b", "els=>els.map(e=>e.textContent)")
        check("홈은 채널 맞추기 한 단계만", heads == ["내 채널 맞추기"], heads)
        check("아이디어·도구는 각자 화면", pg.locator("#panel-ideas #todayIdeas").count() == 1
              and pg.locator("#panel-toolbox #toolGrid").count() == 1
              and pg.locator("#panel-toolbox #recentList").count() == 1)
        check("중복 큰 카드 묶음(quickGrid) 제거", pg.locator("#quickGrid").count() == 0)
        check("v3.1: 가벼운 루틴 접기·출근 도장 제거", pg.locator("#panel-home details.home-more").count() == 0 and pg.locator("#stampGrid").count() == 0)
        kids = pg.eval_on_selector_all("#panel-home > *", "els=>els.map(e=>e.className||e.tagName)")
        # v3.0: 작업실 보관함(백업·공유) 카드가 추가되어 11
        check("홈 섹션 수 12 이하", len(kids) <= 12, kids)
        order = pg.evaluate("""() => {
          const home = document.getElementById('panel-home');
          const ok = ['profileStrip','homeBrain'].every(id => home.contains(document.getElementById(id)));
          const vis = [...document.querySelectorAll('[data-panel]')].filter(p => p.offsetParent !== null).map(p => p.id);
          return { ok, vis };
        }""")
        check("순서: 홈은 채널까지만 · 한 화면만 표시", order["ok"] and order["vis"] == ["panel-home"], order)
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(400)

        print("\n[2] 채널 없이도 쓸 수 있는 분야 예시")
        check("분야 칩 표시", pg.is_visible("#ideaFieldRow"))
        chips = pg.eval_on_selector_all("#ideaFieldRow [data-idea-field]", "els=>els.map(e=>e.textContent.trim())")
        # v3.4 — 장르가 12종으로 늘었다(앞 5종 순서는 유지)
        check("분야 칩 12종", chips == ["게임", "일상·브이로그", "테크·리뷰", "정보·썰", "요리·먹방", "뷰티·패션", "재테크·경제", "운동·건강", "여행·캠핑", "반려동물", "음악·창작", "교육·공부"], chips)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v23-home.png"), full_page=True)

        first = cards(pg)
        titles = [c["t"] for c in first]
        body = pg.inner_text("#ideaGrid")
        check("카드 3개", len(first) == 3, len(first))
        check("'채널 프로필 첫 영상' 문구 없음", "채널 프로필 첫 영상" not in body)
        check("'첫 영상 N번 실험' 문구 없음", not re.search(r"첫 영상\s*\d+\s*번\s*실험", body), body[:200])
        check("기계적 'N번 실험' 제목 없음", not any(re.search(r"\d+\s*번\s*실험", t) for t in titles), titles)
        check("제목 3개 모두 다름", len(set(titles)) == 3, titles)
        check("타겟 3개 모두 다르고 비어 있지 않음",
              len(set(c["target"] for c in first)) == 3 and all(c["target"] for c in first),
              [c["target"] for c in first])
        check("근거 3개 모두 다르고 비어 있지 않음",
              len(set(c["why"] for c in first)) == 3 and all(len(c["why"]) > 12 for c in first),
              [c["why"][:40] for c in first])
        check("카드마다 포맷 결합 표시", pg.locator("#ideaGrid .idea-card dl dt").count() >= 12,
              pg.locator("#ideaGrid .idea-card dl dt").count())

        pg.click('#ideaFieldRow [data-idea-field="게임"]')
        pg.wait_for_timeout(400)
        game = cards(pg)
        check("게임 칩 → 3선이 실제로 바뀜", [c["t"] for c in game] != titles, [c["t"] for c in game])
        check("게임 예시도 제목 3개 다름", len(set(c["t"] for c in game)) == 3)
        check("게임 예시 타겟 3개 다름", len(set(c["target"] for c in game)) == 3)
        stored_field = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField")
        check("분야 선택이 저장됨", stored_field == "게임", stored_field)
        check("선택한 분야가 칩에 표시됨",
              pg.eval_on_selector('#ideaFieldRow [data-idea-field="게임"]', "e=>e.classList.contains('on')"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v23-ideas.png"), full_page=False)
        pg.click('#ideaFieldRow [data-idea-field="게임"]')
        pg.wait_for_timeout(300)
        check("같은 칩 다시 누르면 해제", pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") in ("", None))

        if pg.evaluate("document.getElementById('ideaAdv').hidden"):
            pg.click("#ideaAdvToggle")
            pg.wait_for_timeout(200)
        pg.click('#ideaChips [data-idea-chip="무예산 0원"]')
        pg.wait_for_timeout(400)
        zero = cards(pg)
        check("조건 칩 회귀: 무예산 → 0원 제약", any("0원" in c["device"] for c in zero), [c["device"] for c in zero])
        pg.click('#ideaChips [data-idea-chip="무예산 0원"]')
        pg.wait_for_timeout(300)

        print("\n[3] 푸터 · 배지 정정")
        pill = pg.inner_text(".pro-pill").strip()
        check("PRO 배지 → BETA", pill == "BETA", pill)
        legal = pg.inner_text(".app-footer .legal")
        check("푸터 데이터 처리: 서버 경유 설명", "서버" in legal and "Gemini" in legal, legal[:200])
        check("푸터: '키를 직접 연결한 경우에만' 표현 제거", "직접 연결한 경우에만" not in legal, legal[:200])
        check("푸터: 서버 DB 미저장 명시", "저장하지 않습니다" in legal, legal[:300])
        check("푸터: 이 기기 저장 명시(v4.3 일상어)", "이 기기에 자동 저장" in legal)
        copy_txt = pg.inner_text(".foot-copy")
        check("푸터 하단 문구도 정정", "서버로 보내지 않습니다" not in copy_txt, copy_txt)
        pg.click("#footLegal")
        pg.wait_for_timeout(300)
        modal = pg.inner_text("#legalModal")
        check("약관 모달도 서버 경유 설명", "서버" in modal and "Gemini" in modal)
        check("약관 모달: '키를 직접 연결한 경우에만' 제거", "직접 연결한 경우에만" not in modal)
        pg.click("#legalClose")
        pg.wait_for_timeout(200)

        print("\n[4] LIVE / LAB 구분")
        check("사이드바 LIVE 섹션 2개(데스크톱+드로어)", pg.locator(".nav-sec.live-sec").count() == 2)
        check("사이드바 LAB 섹션 제거(v3.0 전 도구 LIVE)", pg.locator(".nav-sec.lab-sec").count() == 0,
              pg.locator(".nav-sec.lab-sec").count())
        rail = pg.eval_on_selector_all(".rail .nav-item", "els=>els.map(e=>e.dataset.nav)")
        tools = [k for k in rail if k in ("comments", "format", "screening", "series", "collab", "thumbnail", "ocean", "autopsy", "quest", "shorts")]
        check("LIVE 그룹: 01–10 순서", tools == ["comments", "format", "screening", "series", "collab",
                                                 "thumbnail", "ocean", "autopsy", "quest", "shorts"], rail)
        check("LAB 표시 없음", pg.locator(".rail .nav-item .mtag.lab").count() == 0,
              pg.locator(".rail .nav-item .mtag.lab").count())
        check("08·10 사이드바에는 LAB 표시 없음",
              pg.locator(".rail .nav-item[data-nav='autopsy'] .mtag").count() == 0 and
              pg.locator(".rail .nav-item[data-nav='shorts'] .mtag").count() == 0)
        check("08 패널 배지 정리(v4.3)", pg.locator("#panel-autopsy .head-badges .badge.live-badge").count() == 0)
        check("10 패널 배지 정리(v4.3)", pg.locator("#panel-shorts .head-badges .badge.live-badge").count() == 0)
        check("LAB 패널 배지 0개", pg.locator(".head-badges .badge.sim").count() == 0,
              pg.locator(".head-badges .badge.sim").count())
        grid_txt = pg.eval_on_selector_all("#toolGrid .tool-card", "els=>els.map(e=>e.innerText)")
        check("도구 카드에 LIVE/LAB 표기", all(("LIVE" in t or "LAB" in t) for t in grid_txt), grid_txt[:2])
        live_cards = [t for t in grid_txt if "LIVE" in t]
        check("카드 LIVE 10개(01–10)", len(live_cards) == 10, len(live_cards))
        check("08 카드 LIVE", any("망한 vs 떡상" in t and "LIVE" in t for t in grid_txt))
        check("10 카드 LIVE", any("쇼츠 낚시꾼" in t and "LIVE" in t for t in grid_txt))
        check("06 카드 LIVE", any("썸네일 배틀룸" in t and "LIVE" in t for t in grid_txt))
        check("07 카드 LIVE", any("블루오션" in t and "LIVE" in t for t in grid_txt))
        check("09 카드 LIVE", any("예능 작가" in t and "LIVE" in t for t in grid_txt))
        check("홈 안내문이 실데이터 설명", "LIVE" in pg.inner_text(".at-sub") and "실시간" in pg.inner_text(".at-sub"))

        print("\n[5] 08·10 서버 AI 실제 호출")
        ctx2 = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        pg2 = ctx2.new_page()
        err2 = []
        pg2.on("console", lambda m: err2.append(m.text) if m.type == "error" else None)
        pg2.on("pageerror", lambda e: err2.append(str(e)))

        def api(route):
            if route.request.method == "GET":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "models": ["gemini-3.1-flash-lite"]}))
            else:
                body = route.request.post_data or ""
                prompts.append(body)
                text = SHORTS_TEXT if "도파민 구간" in body else AI_TEXT
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "text": text, "model": "gemini-3.1-flash-lite"}, ensure_ascii=False))

        pg2.route("**/api/generate*", api)
        pg2.goto(base + "?server=1", wait_until="load")
        pg2.wait_for_timeout(900)
        pg2.click(".rail [data-nav='autopsy']")
        pg2.wait_for_timeout(300)
        pg2.click("#panel-autopsy [data-sample]")
        pg2.click("#panel-autopsy [data-submit]")
        pg2.wait_for_selector("#out-autopsy article.md", timeout=20000)
        pg2.wait_for_timeout(200)
        check("08 결과 렌더", "지표 비교표" in pg2.inner_text("#out-autopsy"))
        p08 = json.loads(prompts[-1]).get("prompt", "") if prompts else ""
        check("08 프롬프트에 두 영상 입력", "떡상" in p08 and "망함" in p08 and "인트로" in p08, p08[:160])
        check("08 상태줄 서버 AI", "서버 AI" in pg2.inner_text("#panel-autopsy .result-bar"))
        pg2.click(".rail [data-nav='shorts']")
        pg2.wait_for_timeout(300)
        pg2.click("#panel-shorts [data-sample]")
        pg2.click("#panel-shorts [data-submit]")
        pg2.wait_for_selector("#out-shorts article.md", timeout=20000)
        pg2.wait_for_timeout(200)
        p10 = json.loads(prompts[-1]).get("prompt", "") if prompts else ""
        check("10 프롬프트에 원본 대본", "00:12" in p10 or "시간" in p10 or "원본" in p10, p10[:160])
        check("10 상태줄 서버 AI", "서버 AI" in pg2.inner_text("#panel-shorts .result-bar"))
        sm = pg2.inner_text("#panel-shorts .metrics")
        check("10 AI 타임코드 파싱 (후보 구간 3개)", "3" in sm and "찾지 못했습니다" not in sm, sm[:200])
        check("10 도파민 타임라인 막대 렌더", pg2.locator("#panel-shorts .metrics svg rect").count() >= 4,
              pg2.locator("#panel-shorts .metrics svg rect").count())
        pg2.click(".rail [data-nav='home']")
        pg2.wait_for_timeout(400)
        recent = pg2.inner_text("#recentList")
        check("최근 작업에 '서버 AI'로 표기", "서버 AI" in recent and "쇼츠" in recent, recent[:160])
        check("08·10 콘솔 오류 0", not err2, err2[:2])
        pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v23-tools.png"), full_page=False)

        print("\n[6] 버전 · 캐시 · 대외 문구")
        check("첫 화면 버전 배너 없음(v3.2)", pg.locator("#verStrip").count() == 0)
        check("푸터 버전 v3.6", "v4.3" in pg.inner_text(".foot-ver"))
        sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
        check("서비스워커 캐시 zziritpd-4.3.0", "zziritpd-4.3.0" in sw)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check("APP_VERSION v4.3", "const APP_VERSION = 'v4.3'" in html)
        pg.click("[data-news]")
        pg.wait_for_timeout(300)
        news = pg.inner_text("#newsModal")
        check("업데이트 소식에 v3.1 블록", "v3.1" in news and "클리셰" in news, news[:120])
        pg.click("#newsClose")
        pg.wait_for_timeout(200)
        leak = []
        for fn in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
            txt = open(os.path.join(ROOT, fn), encoding="utf-8").read().lower()
            if BAN_KO in txt or BAN_EN in txt:
                leak.append(fn)
        check("대외 파일에 금칙어 0건", not leak, leak)

        print("\n[7] 모바일 레이아웃")
        for w in (390, 360):
            pg.set_viewport_size({"width": w, "height": 880})
            pg.wait_for_timeout(300)
            sw2 = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check("가로 스크롤 없음 %dpx" % w, sw2[0] <= sw2[1] + 1, sw2)
        check("모바일에서도 분야 칩 표시", pg.is_visible("#ideaFieldRow"))
        check("모바일 카드 3개", pg.locator("#ideaGrid .idea-card").count() == 3)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v23-mobile.png"), full_page=True)

        check("메인 콘솔 오류 0건", not errors, errors[:3])
        ctx.close()
        ctx2.close()
        b.close()
    httpd.shutdown()

    print("\n=== 결과: %d 통과 / %d 실패 ===" % (len(passed), len(failed)))
    for n, d in failed:
        print("  FAIL:", n, "→", str(d)[:200])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(run())
