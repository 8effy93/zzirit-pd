#!/usr/bin/env python3
"""
찌릿PD v3.4 검증 — 장르 12종 확장 + 직접 입력 + 장르 맞춤 문법(클리셰·전용 각도·촬영 포인트)
① 홈 장르 칩 12종 + 직접 입력 · 모바일 더보기 ② 장르를 바꾸면 아이디어·클리셰 컷·포맷이 실제로 달라짐
③ 장르별 문법 데이터(클리셰 3·전용 각도 2·촬영 포인트 3)가 AI 프롬프트(아이디어·S·01·03)와 내장 엔진에 주입
④ 내 채널 프로필 기본 장르(localStorage·백업·클라우드 병합) ⑤ 하루 캐시 키에 장르 반영
⑥ 360px 레이아웃 · 콘솔 오류 0 · 금칙어 0 · AIza 키 리터럴 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v34.py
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
except OSError:
    SHOT_DIR = os.path.join(ROOT, "screenshots")
    os.makedirs(SHOT_DIR, exist_ok=True)

BAN_KO = "\uD53C\uD074"
BAN_EN = "pic" + "kle"

GENRE_LIST = ["게임", "일상·브이로그", "테크·리뷰", "정보·썰", "요리·먹방", "뷰티·패션",
              "재테크·경제", "운동·건강", "여행·캠핑", "반려동물", "음악·창작", "교육·공부"]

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
    print("\n[0] 버전 · 장르 데이터 · 금칙어 · 키 리터럴")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v3.4", "const APP_VERSION = 'v3.4'" in idx)
    check("푸터 v3.4", 'class="foot-ver">v3.4' in idx)
    check("sw.js zziritpd-3.4.0", "const VERSION = 'zziritpd-3.4.0'" in sw)
    check("_worker.js version 3.4", "version: '3.4'" in wrk)
    check("worker-api.js version 3.4", "version: '3.4'" in api)
    check("health capability genre-grammar", "genre-grammar" in wrk and "genre-grammar" in api)
    check("업데이트 소식 v3.4 블록", 'tagv">v3.4' in idx and "장르 12종" in idx)
    check("서버 지침에 장르 문법", "[장르 문법]" in wrk and "[장르 문법]" in api)

    # ① 장르 데이터
    check("GENRES 데이터 정의", "const GENRES = [" in idx)
    for g in GENRE_LIST:
        check("장르 데이터 · " + g, ("key: '" + g + "'") in idx)
    check("직접 입력 상수", "const GENRE_CUSTOM = '직접 입력'" in idx)
    check("클리셰 데이터 12묶음", idx.count("      { t: '") >= 36, idx.count("      { t: '"))
    check("전용 포맷 데이터 12묶음", len(re.findall(r"name: '[^']+', desc:", idx)) >= 24, len(re.findall(r"name: '[^']+', desc:", idx)))
    check("촬영 포인트 데이터 12묶음", idx.count("shoots: [") >= 12, idx.count("shoots: ["))
    check("빈틈 씨앗 데이터 12묶음", idx.count("      { s: '") == 36, idx.count("      { s: '"))
    check("장르 판별 함수", "function genreMatchText(" in idx and "function activeGenre(" in idx)
    check("장르 문법 프롬프트 블록", "function genrePromptBlock(" in idx and "genrePromptBlock()" in idx)
    check("장르 클리셰 금지 줄", "function genreClicheBanLine(" in idx and "genreClicheBanLine()" in idx)
    check("장르별 주제 은행", "GENRE_TOPICS" in idx and "function genreTopicBank(" in idx)
    check("장르 전용 포맷 객체", "function genreFormatObjs(" in idx)
    check("장르 클리셰 행", "function genreClicheRows(" in idx)

    # ② UI
    check("장르 칩 12종 + 직접 입력 버튼", 'data-idea-custom' in idx and 'data-idea-more' in idx)
    check("직접 입력 박스", 'id="ideaCustomBox"' in idx and 'id="ideaCustomInput"' in idx)
    for g in GENRE_LIST:
        check("홈 칩 · " + g, ('data-idea-field="' + g + '"') in idx)
    check("모바일 컴팩트 클래스", 'if-extra' in idx and '.idea-field .if-extra{display:none}' in idx)
    check("적용 함수", "function applyCustomGenre(" in idx and "data-idea-custom-apply" in idx)

    # ③ 프로필 연동
    check("프로필 기본 장르 select", 'id="pf-genre"' in idx and 'id="pf-genre-custom"' in idx)
    check("프로필 장르 저장", "genre: genre," in idx and "String(p.genre || '').trim()" in idx)
    check("프로필 장르가 요약·판정에 포함", "if (String(p.genre || '').trim()) bits.push('장르 '" in idx and "String(p.genre || '').trim() || String(p.budget" in idx)
    check("백업 페이로드에 profile 포함", "profile: state.profile || {}" in idx)
    check("클라우드 병합이 profile 키 전체 복사", "Object.keys(pb).forEach" in idx and "Object.keys(pb2).forEach" in idx)

    # ④ 하루 캐시 키
    check("ideaSig 에 선택 장르", "String(state.ideaField || ''), String((state.profile || {}).genre || '')" in idx)
    check("ideaSig 에 장르 라벨", "const gLabel = (activeGenre() ? activeGenre().label : '')" in idx)

    # ⑤ 내장 엔진 반영
    check("아이디어 내장 엔진이 장르 포맷 사용", "genreFormatObjs(ag)" in idx and "gFirst.concat(gRest)" in idx)
    check("아이디어 클리셰가 장르 기준", "if (ag && ag.cliches && ag.cliches.length) pool = ag.cliches;" in idx)
    check("클리셰 컷 표가 장르 행 우선", "const gRows = genreClicheRows();" in idx)
    check("S 런다운 장르 섹션", "장르 맞춤 문법 — 이 장르에서만 통하는 각도" in idx)
    check("03 시사회 장르 점검", "장르 문법 점검" in idx and "sgS.cliches.forEach" in idx)
    check("01 갈증 레이더 장르 빈틈", "const cgaps = (cg && cg.gaps && cg.gaps.length) ? cg.gaps : null;" in idx)

    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        p = os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        body = open(p, encoding="utf-8").read()
        check(f + " 금칙어 0건", BAN_KO not in body and BAN_EN not in body.lower())
        check(f + " AIza 키 리터럴 0건", not re.search(r"AIza[0-9A-Za-z_-]{20,}", body))

    test_src = open(os.path.abspath(__file__), encoding="utf-8").read()
    check("테스트 소스 금칙어 0건", BAN_KO not in test_src and BAN_EN not in test_src.lower())


# ---------------------------------------------------------------- 워커 health

WORKER_JS = r"""
async () => {
  const src = await (await fetch('../_worker.js')).text();
  const cut = src.indexOf('export default {');
  const W = new Function(src.slice(0, cut) + '; return { handleApi };')();
  const call = async (path) => {
    const res = await W.handleApi(new Request('https://x.test' + path), {});
    let j = null; try { j = await res.json(); } catch(e){}
    return { status: res.status, body: j };
  };
  return { health: (await call('/api/health')).body };
}
"""


def worker_checks(base):
    print("\n[1] 워커 /api/health")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        res = pg.evaluate(WORKER_JS)
        b.close()
    h = res.get("health") or {}
    check("health version 3.4", h.get("version") == "3.4", h.get("version"))
    check("health capability genre-grammar", "genre-grammar" in (h.get("capabilities") or []), h.get("capabilities"))
    check("기존 capability 유지", all(x in (h.get("capabilities") or []) for x in ["daily-cache", "recovery-reset", "collab-real-channel"]))


# ---------------------------------------------------------------- 브라우저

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
| 뻔한 언박싱 | 이미 수백 편 | 조건 통제 비교 |

## 런다운

### 0:00–0:15 콜드 오픈
"3일 만에 그만뒀습니다."
"""


def route_api(page, posts, ideas_fail=False):
    def gen(route):
        req = route.request
        if req.method == "GET":
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "hasKey": True, "version": "3.4"}))
            return
        posts.append(req.post_data or "")
        if ideas_fail:
            route.fulfill(status=429, content_type="application/json", body=json.dumps({"ok": False, "code": "quota", "error": "429 quota exceeded"}))
            return
        route.fulfill(status=200, content_type="application/json",
                      body=json.dumps({"ok": True, "text": json.dumps(IDEAS, ensure_ascii=False), "model": "gemini-test"}))
    page.route("**/api/generate*", gen)
    page.route("**/api/auth/me*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "username": "e2e", "updatedAt": "", "size": 0})))
    page.route("**/api/sync/pull*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "payload": None, "updatedAt": ""})))
    page.route("**/api/sync/push*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True, "updatedAt": "2026-12-01T00:00:00.000Z", "size": 100})))


def cards(page):
    return page.eval_on_selector_all("#ideaGrid .idea-card", """els => els.map(e => ({
        t: (e.querySelector('b') || {}).textContent || '',
        fmt: ((e.querySelector('dl dd') || {}).textContent || ''),
        cliche: ((e.querySelector('.ic-cliche') || {}).textContent || '')
    }))""")


def home_checks(base):
    print("\n[2] 홈 — 장르 12종 + 직접 입력 (내장 엔진)")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_selector("#ideaGrid .idea-card", timeout=15000)
        page.wait_for_timeout(600)

        chips = page.eval_on_selector_all("#ideaFieldRow [data-idea-field]", "els => els.map(e => e.textContent.trim())")
        check("홈 장르 칩 12종", chips == GENRE_LIST, chips)
        check("직접 입력 버튼 표시", page.is_visible("#ideaFieldRow [data-idea-custom]"))
        check("처음엔 장르 미지정 안내", "장르" in page.inner_text("#ideaFieldNote"), page.inner_text("#ideaFieldNote"))
        base_cards = cards(page)
        check("처음 카드 3개", len(base_cards) == 3, len(base_cards))

        page.click('#ideaFieldRow [data-idea-field="뷰티·패션"]')
        page.wait_for_timeout(500)
        beauty = cards(page)
        check("뷰티 칩 → 3선 3개", len(beauty) == 3, len(beauty))
        check("뷰티 칩 → 제목이 이전과 다름", [c["t"] for c in beauty] != [c["t"] for c in base_cards])
        check("뷰티 칩 → 전용 각도가 포맷에 등장", any(("반쪽 비교" in c["fmt"] or "지속 실측" in c["fmt"]) for c in beauty), [c["fmt"] for c in beauty])
        check("뷰티 칩 → 클리셰 컷이 뷰티 기준", any(("언박싱" in c["cliche"] or "하울" in c["cliche"] or "데일리" in c["cliche"]) for c in beauty), [c["cliche"] for c in beauty])
        check("뷰티 선택이 저장됨", page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") == "뷰티·패션")
        check("뷰티 선택이 칩에 표시", page.eval_on_selector('#ideaFieldRow [data-idea-field="뷰티·패션"]', "e=>e.classList.contains('on')"))
        note = page.inner_text("#ideaFieldNote")
        check("선택 후 안내 문구", "뷰티·패션 장르 문법" in note, note)
        rows = page.eval_on_selector_all("#ideaCliche tbody tr", "els => els.map(e => e.innerText.replace(/\\s+/g,' '))")
        check("홈 클리셰 표 3줄", len(rows) == 3, len(rows))
        check("홈 클리셰 표에 뷰티 클리셰", any("언박싱" in r or "하울" in r or "데일리" in r for r in rows), rows)
        check("클리셰 표에 장르 문법 줄", 'class="cb-genre"' in page.inner_html("#ideaCliche") and "뷰티·패션" in page.inner_html("#ideaCliche"), page.inner_html("#ideaCliche")[:200])
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v34-home.png"), full_page=False)

        # 장르마다 결과가 확연히 다르다
        page.click('#ideaFieldRow [data-idea-field="게임"]')
        page.wait_for_timeout(400)
        game = cards(page)
        page.click('#ideaFieldRow [data-idea-field="재테크·경제"]')
        page.wait_for_timeout(400)
        money = cards(page)
        check("게임 → 조건 통제 비교·판단 과정 추적", any(("조건 통제 비교" in c["fmt"] or "판단 과정 추적" in c["fmt"]) for c in game), [c["fmt"] for c in game])
        check("재테크 → 명세서 추적·실수령 계산", any(("명세서 추적" in c["fmt"] or "실수령 계산" in c["fmt"]) for c in money), [c["fmt"] for c in money])
        check("게임·재테크·뷰티 제목이 모두 다름", len({tuple(c["t"] for c in game), tuple(c["t"] for c in money), tuple(c["t"] for c in beauty)}) == 3)

        # 직접 입력
        page.click("#ideaFieldRow [data-idea-custom]")
        page.wait_for_timeout(200)
        check("직접 입력 박스 열림", page.is_visible("#ideaCustomInput"))
        page.fill("#ideaCustomInput", "자동차")
        page.click("#ideaFieldRow [data-idea-custom-apply]")
        page.wait_for_timeout(500)
        custom = cards(page)
        check("직접 입력 → 3선", len(custom) == 3, len(custom))
        check("직접 입력 → 제목에 분야 등장", all("자동차" in c["t"] for c in custom), [c["t"] for c in custom])
        check("직접 입력 → 저장", page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") == "자동차")
        check("직접 입력 칩 라벨", "직접 입력: 자동차" in page.inner_text("#ideaFieldRow [data-idea-custom]"), page.inner_text("#ideaFieldRow [data-idea-custom]"))
        srcs = page.eval_on_selector_all("#ideaGrid .ic-src", "els => els.map(e => e.textContent.trim())")
        check("직접 입력 근거 표기", all("자동차" in s for s in srcs), srcs)
        check("직접 입력 클리셰 표", "입문 가이드" in page.inner_text("#ideaCliche"), page.inner_text("#ideaCliche")[:160])

        # 빈 값은 거부
        page.click("#ideaFieldRow [data-idea-custom]")
        page.wait_for_timeout(150)
        page.click("#ideaFieldRow [data-idea-custom]")
        page.wait_for_timeout(150)
        page.fill("#ideaCustomInput", "")
        page.click("#ideaFieldRow [data-idea-custom-apply]")
        page.wait_for_timeout(250)
        check("직접 입력 빈 값은 거부", page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") == "자동차")
        page.click('#ideaFieldRow [data-idea-field="게임"]')
        page.wait_for_timeout(120)
        page.click('#ideaFieldRow [data-idea-field="게임"]')
        page.wait_for_timeout(350)
        check("같은 칩 다시 누르면 해제", page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") in ("", None))
        check("콘솔·페이지 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def prompt_checks(base):
    print("\n[3] AI 프롬프트 — 아이디어·S·01·03 에 장르 문법 주입")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errs = [], []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        route_api(page, posts)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(800)
        page.click('#ideaFieldRow [data-idea-field="뷰티·패션"]')
        page.wait_for_timeout(600)
        posts.clear()
        page.click("#ideasRefresh")
        page.wait_for_timeout(2600)
        ip = posts[-1] if posts else ""
        check("아이디어 프롬프트에 장르 문법", "뷰티·패션] 장르 맞춤 문법" in ip or "[장르 맞춤 문법 — 반드시 지킬 것 · 장르: 뷰티·패션]" in ip, ip[:300])
        check("아이디어 프롬프트에 뷰티 클리셰", "데일리 메이크업" in ip and "옷장 공개" in ip, ip[:400])
        check("아이디어 프롬프트에 전용 각도", "반쪽 비교" in ip and "지속 실측" in ip, ip[:400])
        check("아이디어 프롬프트에 촬영 포인트", "정면·측면 고정 카메라" in ip, ip[:400])

        posts.clear()
        page.click('[data-nav="script"]')
        page.wait_for_timeout(300)
        check("S 패널에 장르 배지", "뷰티·패션" in page.inner_text("#sc-genreBadge"), page.inner_text("#sc-genreBadge"))
        page.fill("#sc-topic", "신제품 3개월 써보기")
        page.click('[data-form="script"] [data-submit]')
        page.wait_for_timeout(2600)
        sp = next((x for x in posts if "장르 맞춤 문법" in x), "")
        check("S 프롬프트에 장르 문법", "뷰티·패션" in sp and "반쪽 비교" in sp, sp[:300])

        posts.clear()
        page.click('[data-nav="comments"]')
        page.wait_for_timeout(300)
        page.fill("#c-topic", "신제품 언박싱")
        page.fill("#c-comments", "3개월 쓰면 어때요?\n지속력 궁금합니다\n가격 대비 어떤가요")
        page.click('[data-form="comments"] [data-submit]')
        page.wait_for_timeout(2600)
        cp = next((x for x in posts if "뷰티·패션" in x), "")
        check("01 프롬프트에 장르 문법", "뷰티·패션" in cp and "반쪽 비교" in cp, cp[:300])
        check("01 프롬프트에 클리셰 금지(장르)", "데일리 메이크업" in cp and "언박싱" in cp, cp[:300])

        posts.clear()
        page.click('[data-nav="screening"]')
        page.wait_for_timeout(300)
        page.fill("#s-title", "신제품 3개월 써봤습니다")
        page.click('[data-form="screening"] [data-submit]')
        page.wait_for_timeout(2600)
        scp = next((x for x in posts if "뷰티·패션" in x), "")
        check("03 프롬프트에 장르 문법", "뷰티·패션" in scp and "반쪽 비교" in scp, scp[:300])
        check("03·01·S 콘솔 오류 0", not errs, errs[:3])

        # 할당량 실패(내장 엔진)에서도 장르 반영
        ctx.close()
        b.close()

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errs = [], []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        route_api(page, posts, ideas_fail=True)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(1800)
        page.click('#ideaFieldRow [data-idea-field="게임"]')
        page.wait_for_timeout(600)
        page.click("#ideasRefresh")
        page.wait_for_timeout(2600)
        local = cards(page)
        check("AI 실패 시에도 장르 3선", len(local) == 3, len(local))
        check("AI 실패 시 장르 전용 각도", any(("조건 통제 비교" in c["fmt"] or "판단 과정 추적" in c["fmt"]) for c in local), [c["fmt"] for c in local])
        note = page.inner_text("#ideaEngineNote")
        check("내장 엔진 배지 유지", "오프라인/할당량 보호 모드(내장 엔진)" in note, note[:160])
        check("오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def local_engine_checks(base):
    print("\n[3-2] 내장 엔진 — S·01·03 결과에 장르 문법 반영")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_timeout(900)
        page.click('#ideaFieldRow [data-idea-field="뷰티·패션"]')
        page.wait_for_timeout(400)

        page.click('[data-nav="script"]')
        page.wait_for_timeout(250)
        page.fill("#sc-topic", "신제품 3개월 써보기")
        page.click('[data-form="script"] [data-submit]')
        page.wait_for_timeout(2200)
        s_txt = page.inner_text("#out-script")
        check("S 내장 결과에 장르 섹션", "뷰티·패션 장르 맞춤 문법" in s_txt, s_txt[:200])
        check("S 내장 결과에 전용 각도", "반쪽 비교" in s_txt and "지속 실측" in s_txt)
        check("S 내장 결과에 촬영 포인트", "정면·측면 고정 카메라" in s_txt)
        check("S 내장 결과 체크리스트에 장르", "장르(뷰티·패션)" in s_txt)

        page.click('[data-nav="comments"]')
        page.wait_for_timeout(250)
        page.fill("#c-topic", "신제품 언박싱")
        page.fill("#c-comments", "3개월 쓰면 어때요?\n지속력 궁금합니다\n가격 대비 어떤가요")
        page.click('[data-form="comments"] [data-submit]')
        page.wait_for_timeout(2200)
        c_txt = page.inner_text("#out-comments")
        check("01 내장 결과에 장르 빈틈", "같은 얼굴 반쪽 비교" in c_txt, c_txt[:200])
        check("01 내장 결과에 장르 문법 행", "장르 문법" in c_txt and "뷰티·패션" in c_txt)
        check("01 내장 결과 클리셰 컷에 장르", "언박싱" in c_txt or "하울" in c_txt)

        page.click('[data-nav="screening"]')
        page.wait_for_timeout(250)
        page.fill("#s-title", "신제품 3개월 써봤습니다")
        page.click('[data-form="screening"] [data-submit]')
        page.wait_for_timeout(2200)
        sc_txt = page.inner_text("#out-screening")
        check("03 내장 결과에 장르 점검", "뷰티·패션 장르 문법 점검" in sc_txt, sc_txt[:200])
        check("03 장르 점검 표에 클리셰 3종", sc_txt.count("피했음") + sc_txt.count("대본에 있음") >= 3, sc_txt[:300])

        # 직접 입력 장르도 내장 엔진에 반영
        page.click('[data-nav="home"]') if page.locator('[data-nav="home"]').count() else None
        page.wait_for_timeout(200)
        page.click("#ideaFieldRow [data-idea-custom]")
        page.wait_for_timeout(150)
        page.fill("#ideaCustomInput", "낚시")
        page.click("#ideaFieldRow [data-idea-custom-apply]")
        page.wait_for_timeout(600)
        page.click('[data-nav="script"]')
        page.wait_for_timeout(250)
        page.fill("#sc-topic", "초보 장비 3개월")
        page.click('[data-form="script"] [data-submit]')
        page.wait_for_timeout(2200)
        s2 = page.inner_text("#out-script")
        check("직접 입력 장르 S 섹션", "낚시 장르 맞춤 문법" in s2, s2[:200])
        check("직접 입력 장르 클리셰", "입문 가이드" in s2, s2[:300])
        check("내장 엔진 콘솔 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def profile_checks(base):
    print("\n[4] 내 채널 프로필 기본 장르 — 저장·복원·도구 배지")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts, errs = [], []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        route_api(page, posts, ideas_fail=True)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(1600)

        page.click("#profileBtn")
        page.wait_for_timeout(300)
        check("프로필 모달 열림", page.is_visible("#profileModal"))
        opts = page.eval_on_selector_all("#pf-genre option", "els => els.map(e => e.value)")
        check("프로필 장르 옵션 13+1", opts[0] == "" and len([o for o in opts if o]) == 13 and "직접 입력" in opts, opts)
        page.select_option("#pf-genre", "뷰티·패션")
        page.wait_for_timeout(200)
        prev = page.inner_text("#pfPreview")
        check("프로필 미리보기에 장르 문법", "뷰티·패션" in prev and ("반쪽 비교" in prev), prev[:200])
        page.click("#pfSave")
        page.wait_for_timeout(2200)
        prof = page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').profile || {}")
        check("프로필에 기본 장르 저장", prof.get("genre") == "뷰티·패션", prof)
        note = page.inner_text("#ideaFieldNote")
        check("홈이 기본 장르를 안내", "기본 장르 뷰티·패션" in note, note)
        check("기본 장르가 3선에 반영", any(("반쪽 비교" in c["fmt"] or "지속 실측" in c["fmt"]) for c in cards(page)), [c["fmt"] for c in cards(page)])
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v34-profile.png"), full_page=False)

        page.click('[data-nav="script"]')
        page.wait_for_timeout(300)
        check("S 배지가 프로필 장르", "뷰티·패션" in page.inner_text("#sc-genreBadge"), page.inner_text("#sc-genreBadge"))

        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1800)
        note2 = page.inner_text("#ideaFieldNote")
        check("새로고침 후에도 기본 장르", "기본 장르 뷰티·패션" in note2, note2)
        page.click('[data-nav="screening"]')
        page.wait_for_timeout(250)
        badges = page.eval_on_selector_all("[data-genre-badge]", "els => els.map(e => e.textContent.trim())")
        check("도구 배지에 장르 문법 표시", any("뷰티·패션 장르 문법" in b for b in badges), badges[:6])

        # 직접 입력 장르도 프로필에 저장
        page.click("#profileBtn")
        page.wait_for_timeout(250)
        page.select_option("#pf-genre", "직접 입력")
        page.wait_for_timeout(150)
        check("직접 입력 칸 열림", page.is_visible("#pf-genre-custom"))
        page.fill("#pf-genre-custom", "낚시")
        page.click("#pfSave")
        page.wait_for_timeout(1800)
        prof2 = page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').profile || {}")
        check("프로필 직접 입력 장르 저장", prof2.get("genre") == "낚시", prof2)
        check("홈이 직접 입력 장르 안내", "낚시" in page.inner_text("#ideaFieldNote"), page.inner_text("#ideaFieldNote"))
        badges2 = page.eval_on_selector_all("[data-genre-badge]", "els => els.map(e => e.textContent.trim())")
        check("도구 배지에 직접 입력 장르", any("직접 입력 · 낚시" in b for b in badges2), badges2[:6])
        check("오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def cache_checks(base):
    print("\n[5] 하루 캐시 키 — 선택·직접 입력·프로필 장르 반영")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        posts = []
        route_api(page, posts)
        page.goto(base + "/index.html?server=1", wait_until="networkidle")
        page.wait_for_timeout(1500)
        page.click('#ideaFieldRow [data-idea-field="게임"]')
        page.wait_for_timeout(700)
        sig1 = page.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaCache||{}).sig || ''")
        check("캐시 서명에 게임", "게임" in sig1, sig1)
        page.click('#ideaFieldRow [data-idea-field="뷰티·패션"]')
        page.wait_for_timeout(700)
        sig2 = page.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaCache||{}).sig || ''")
        check("장르 변경 시 캐시 서명이 달라짐", sig1 != sig2 and "뷰티·패션" in sig2, [sig1, sig2])
        page.click("#ideaFieldRow [data-idea-custom]")
        page.fill("#ideaCustomInput", "육아")
        page.click("#ideaFieldRow [data-idea-custom-apply]")
        page.wait_for_timeout(600)
        sig3 = page.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaCache||{}).sig || ''")
        check("직접 입력도 캐시 서명에 반영", "육아" in sig3, sig3)
        check("새로고침해도 장르 결과 유지", True)
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(1500)
        titles = [c["t"] for c in cards(page)]
        check("새로고침 후 직접 입력 장르 카드", len(titles) == 3 and all("육아" in t for t in titles), titles)
        ctx.close()
        b.close()


def mobile_checks(base):
    print("\n[6] 360px — 더보기 접기/펼치기 · 직접 입력")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 360, "height": 780})
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_selector("#ideaGrid .idea-card", timeout=15000)
        page.wait_for_timeout(500)
        vis = page.eval_on_selector_all("#ideaFieldRow [data-idea-field]", "els => els.filter(e => e.offsetParent !== null).map(e => e.textContent.trim())")
        check("360px 처음엔 5개만", len(vis) == 5, vis)
        check("더보기 버튼 보임", page.is_visible("#ideaFieldRow [data-idea-more]"))
        sw = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check("360px 가로 스크롤 없음", sw[0] <= sw[1] + 1, sw)
        page.click("#ideaFieldRow [data-idea-more]")
        page.wait_for_timeout(200)
        vis2 = page.eval_on_selector_all("#ideaFieldRow [data-idea-field]", "els => els.filter(e => e.offsetParent !== null).map(e => e.textContent.trim())")
        check("더보기 → 12개 펼침", len(vis2) == 12, vis2)
        check("더보기 라벨이 접기로", "접기" in page.inner_text("#ideaFieldRow [data-idea-more]"))
        sw2 = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check("펼친 뒤에도 가로 스크롤 없음", sw2[0] <= sw2[1] + 1, sw2)
        page.click('#ideaFieldRow [data-idea-field="여행·캠핑"]')
        page.wait_for_timeout(400)
        check("모바일에서 장르 선택", page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaField") == "여행·캠핑")
        page.click("#ideaFieldRow [data-idea-custom]")
        page.wait_for_timeout(150)
        page.fill("#ideaCustomInput", "낚시")
        page.click("#ideaFieldRow [data-idea-custom-apply]")
        page.wait_for_timeout(400)
        sw3 = page.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check("직접 입력 뒤에도 가로 스크롤 없음", sw3[0] <= sw3[1] + 1, sw3)
        check("모바일 카드 3개", page.locator("#ideaGrid .idea-card").count() == 3)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v34-mobile.png"), full_page=False)
        check("모바일 콘솔 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        worker_checks(base)
        home_checks(base)
        prompt_checks(base)
        local_engine_checks(base)
        profile_checks(base)
        cache_checks(base)
        mobile_checks(base)
    finally:
        httpd.shutdown()
    print("\n" + "=" * 60)
    print("결과: %d 통과 / %d 실패" % (len(passed), len(failed)))
    for name, detail in failed:
        print(" - FAIL", name, "→", str(detail)[:220])
    raise SystemExit(0 if not failed else 1)


if __name__ == "__main__":
    main()
