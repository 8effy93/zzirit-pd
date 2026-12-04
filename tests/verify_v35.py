#!/usr/bin/env python3
"""
찌릿PD v3.5 검증 — 사용자 관점 개선(첫 화면 정리·문구 정리) + 작업 효율 기능
① 화면 문구: 개발 해시·기술 스펙·자기 홍보 카피 제거, 날짜 동적 표시, 아바타 아이콘, 오타
② 첫 화면: 주제 한 줄 입력 → 런다운 직행 · 세부 조건 접기 · 채널 메모리 부담 없는 표시
③ 이어서 하기: 런다운 → 시사회까지 한 번에 점검 · 전체 복사(깔끔한 텍스트) · 최근 작업에 실제 주제
④ 버전 3.5(푸터·sw·worker·health capability one-tap-flow) · 금칙어 0 · AIza 0
⑤ 360px 레이아웃 · 콘솔 오류 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v35.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading
from datetime import datetime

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
    print("\n[1] 정적 — 문구 정리·버전·금칙어")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 3.7", "version: '4.5.1'" in wrk)
    check("worker-api.js version 3.7", "version: '4.5.1'" in api)
    check("worker capability one-tap-flow", "'one-tap-flow'" in wrk and "'one-tap-flow'" in api)
    check("기존 capability 유지(정적)",
          all(x in wrk for x in ["'genre-grammar'", "'angle-dedupe'", "'daily-cache'", "'collab-real-channel'"]))

    # ① 화면 문구
    home = idx[idx.index('<section class="panel" id="panel-home"'):idx.index("<!-- ================= CH ")]
    workroom = idx[idx.index('<div class="workroom" id="workroom">'):idx.index('<div class="workroom" id="workroom">') + 1800]
    check("홈에 개발 해시 노출 없음", "cs_' + ensureCreatorSeed().slice(0, 11)" not in idx and "창작 지문 cs_" not in idx)
    check("지문 표시가 자연어", "return '내 스타일 · '" in idx)
    check("홈에서 Cloudflare D1 없음", "Cloudflare D1" not in home)
    check("홈에서 PBKDF2 없음", "PBKDF2" not in home)
    check("홈에서 AES-GCM 없음", "AES-GCM" not in home)
    check("홈에서 localStorage 없음(보관함 포함)", "localStorage" not in home)
    check("보관함 안내가 일상어", "작업 기록은 <b>이 기기에 자동 저장</b>되고" in workroom and "PBKDF2" not in workroom)
    check("LIVE 5종 반영 제거", "LIVE 5종" not in idx)
    check("히어로 자기 홍보 카피 제거", "포화된 시장에서" not in idx and "ChatGPT 대신" not in idx)
    check("히어로 실용 카피", "주제 한 줄이면" in idx and "촬영 가능한 구성안" in idx)
    check("사용법 요약 카드", "처음 쓰는 분을 위한 사용법" in idx and "이 작업실에서 하는 일" in idx)
    check("날짜 하드코딩 제거", "2026. 11. 30 · MONDAY" not in idx)
    check("아바타 고정 '전' 제거", 'data-profile-open>전</button>' not in idx and 'id="profileAv">전</span>' not in idx)
    check("아바타 대체 아이콘", 'id="i-user"' in idx and "function profileAvatar(" in idx)
    check("오타 바뀜니다 제거", "바뀜니다" not in idx and "그 장르 기준으로 바뀝니다" in idx)
    check("업데이트 내역 v3.5 블록", 'tagv">v3.5' in idx and "첫 화면 정리" in idx)
    check("업데이트 내역 v3.4 유지", 'tagv">v3.4' in idx)

    # ② 첫 화면
    check("주제 한 줄 입력창", 'id="homeQuickTopic"' in idx and 'id="homeQuickForm"' in idx)
    check("빠른 시작 함수", "function quickStartTopic(" in idx)
    check("세부 조건 토글", 'id="ideaAdvToggle"' in idx and 'aria-controls="ideaAdv"' in idx and 'id="ideaAdv" hidden' in idx)
    check("세부 조건 안에 스토리·조건 칩", re.search(r'id="ideaAdv" hidden>\s*<div class="idea-chips story-row" id="storyChips"', idx) is not None)
    check("채널 메모리 부드러운 표시", "선택 · 연결하면 내 채널 맞춤" in idx)
    check("채널 배지도 부드럽게", "선택 · 연결하면 맞춤 분석" in idx)
    check("홈 상단 컴팩트 CSS", ".profile-strip{margin-top:10px" in idx and ".brain-strip{margin-top:8px" in idx)

    # ③ 이어서 하기
    check("원스톱 버튼", 'id="scriptOneShot"' in idx and "function oneShotScreening(" in idx)
    check("원스톱이 제목·대본을 넘김", "setV('script', md)" in idx and "setV('title', title)" in idx)
    check("전체 복사 라벨", idx.count(">전체 복사</button>") == 9)
    check("복사 토스트 문구", "복사되었습니다 · 붙여넣기만 하면 됩니다" in idx)
    check("표 → 일반 텍스트 변환", "cells.join(' · ')" in idx and "표 구분선" in idx)
    check("최근 작업 제목에 주제", "const HIST_LABEL" in idx and "function histFromMd(" in idx and "function migrateHistTitles(" in idx)
    check("도구 이름만 남기지 않음", "return '쇼츠 구간 3';" not in idx)

    check("README v3.5 표기", "v3.5" in readme)

    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        p = os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        body = open(p, encoding="utf-8").read()
        check(f + " 금칙어 0건", BAN_KO not in body and BAN_EN not in body.lower())
        check(f + " AIza 리터럴 0건", not re.search(r"AIza[0-9A-Za-z_-]{20,}", body))

    test_src = open(os.path.abspath(__file__), encoding="utf-8").read()
    check("테스트 소스 금칙어 0건", BAN_KO not in test_src and BAN_EN not in test_src.lower())


# ---------------------------------------------------------------- 워커 health

WORKER_JS = r"""
async () => {
  const src = await (await fetch('../_worker.js')).text();
  const cut = src.indexOf('export default {');
  const W = new Function(src.slice(0, cut) + '; return { handleApi };')();
  const res = await W.handleApi(new Request('https://x.test/api/health'), {});
  let j = null; try { j = await res.json(); } catch(e){}
  return j;
}
"""


def worker_checks(base):
    print("\n[2] 워커 /api/health")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        h = pg.evaluate(WORKER_JS) or {}
        b.close()
    check("health version 3.6", h.get("version") == "4.5.1", h.get("version"))
    check("health capability one-tap-flow", "one-tap-flow" in (h.get("capabilities") or []), h.get("capabilities"))
    check("health 기존 capability 유지", all(x in (h.get("capabilities") or []) for x in ["genre-grammar", "angle-dedupe", "daily-cache"]))


# ---------------------------------------------------------------- 브라우저 검사

TOPIC = "한 달 구독료 17건 해지 실험"


def desktop_checks(base):
    print("\n[3] 데스크톱 — 첫 화면 · 한 줄 시작 · 이어서 하기")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000},
                            permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:220]))
        pg.on("console", lambda m: errs.append("console:" + m.text[:180]) if m.type == "error" else None)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1500)
        check("콘솔·페이지 오류 0", not errs, errs[:3])

        now = datetime.now()
        wk = ["월", "화", "수", "목", "금", "토", "일"][now.weekday()]
        want = "%d. %d. %d · %s요일" % (now.year, now.month, now.day, wk)
        got = pg.inner_text("#homeDate")
        check("상단 날짜가 오늘로 동적 표시", got == want, got)

        av = pg.eval_on_selector("#profileBtn", "e => e.innerHTML")
        check("아바타 기본은 아이콘(글자 아님)", "i-user" in av and "전" not in av, av[:80])
        check("프로필 태그 자연어", pg.inner_text("#profileTag") == "내 채널 기준", pg.inner_text("#profileTag"))
        check("채널 메모리 태그 부드러움", pg.inner_text("#homeBrainTag") == "선택 · 연결하면 내 채널 맞춤", pg.inner_text("#homeBrainTag"))
        fp = pg.inner_text("#ideaFingerprint")
        check("지문 표시가 자연어(해시 없음)", fp.startswith("내 스타일 · ") and "cs_" not in fp, fp)

        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(350)
        check("세부 조건 기본 접힘", pg.evaluate("document.getElementById('ideaAdv').hidden") is True)
        check("스토리 결 칩이 처음엔 안 보임", not pg.is_visible('#storyChips [data-story="역전"]'))
        check("아이디어 카드 3개는 바로 보임", pg.locator("#ideaGrid .idea-card").count() == 3)
        pg.click("#ideaAdvToggle")
        pg.wait_for_timeout(220)
        check("토글 → 세부 조건 펼침", pg.evaluate("document.getElementById('ideaAdv').hidden") is False)
        check("토글 라벨 표시", pg.inner_text("#ideaAdvToggle") == "세부 조건 ▴", pg.inner_text("#ideaAdvToggle"))
        check("펼치면 스토리 결 칩 보임", pg.is_visible('#storyChips [data-story="역전"]'))
        pg.click("#ideaAdvToggle")
        pg.wait_for_timeout(160)
        check("다시 눌러 접힘", pg.evaluate("document.getElementById('ideaAdv').hidden") is True)

        # 주제 한 줄 → 런다운
        pg.click('.rail [data-nav="home"]')
        pg.wait_for_timeout(250)
        pg.fill("#homeQuickTopic", TOPIC)
        pg.click("#homeQuickGo")
        pg.wait_for_selector("#out-script article.md", timeout=20000)
        pg.wait_for_timeout(600)
        check("한 줄 주제 → 런다운 화면", pg.evaluate("location.hash") == "#script", pg.evaluate("location.hash"))
        check("주제가 런다운 입력칸에 들어감", pg.input_value("#sc-topic") == TOPIC, pg.input_value("#sc-topic"))
        check("런다운 결과 생성", len(pg.inner_text("#out-script")) > 500, len(pg.inner_text("#out-script")))
        check("주제가 에피소드 프로젝트로 저장", pg.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').projects||[]).some(p=>p.topic==='%s')" % TOPIC))
        check("원스톱 버튼 노출", pg.is_visible("#scriptOneShot"))
        check("원스톱 버튼 이름", "시사회까지 한 번에 점검" in pg.inner_text("#scriptOneShot"))

        hist = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').history||[]")
        check("최근 작업 제목 = 런다운 · 주제", any(h.get("title") == "런다운 · " + TOPIC for h in hist), [h.get("title") for h in hist])

        # 원스톱 시사회
        pg.click("#scriptOneShot")
        pg.wait_for_timeout(2600)
        check("원스톱 → 시사회 화면", pg.evaluate("location.hash") == "#screening", pg.evaluate("location.hash"))
        s_title = pg.input_value('#panel-screening [name="title"]')
        s_script = pg.input_value('#panel-screening [name="script"]')
        check("시사회 제목 채워짐", TOPIC in s_title, s_title)
        check("런다운 대본이 시사회로 넘어감", "런다운" in s_script and len(s_script) > 500, len(s_script))
        check("시사회 결과 생성", len(pg.inner_text("#out-screening")) > 500, len(pg.inner_text("#out-screening")))

        hist2 = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').history||[]")
        check("시사회 기록도 제목 표시", any(str(h.get("title")).startswith("시사회 · ") for h in hist2), [h.get("title") for h in hist2])

        # 전체 복사
        pg.click('.rail [data-nav="home"]')
        pg.wait_for_timeout(400)
        recent = pg.inner_text("#recentList")
        check("최근 작업 목록에 주제 표시", "런다운 · " + TOPIC in recent.replace("\n", " "), recent[:220])
        check("최근 작업에 도구 이름만 남지 않음", not re.search(r"^\s*런다운\s*$", recent, re.M), recent[:200])

        pg.click('.rail [data-nav="screening"]')
        pg.wait_for_timeout(300)
        cp = pg.locator('#panel-screening [data-act="copy"]')
        check("복사 버튼 이름 전체 복사", "전체 복사" in cp.inner_text(), cp.inner_text())
        pg.evaluate("() => { const w = document.getElementById('toastWrap'); if (w) w.innerHTML = ''; }")
        cp.click()
        pg.wait_for_timeout(700)
        toasts = pg.inner_text("#toastWrap")
        check("복사 후 복사되었습니다 안내", "복사되었습니다" in toasts, toasts[:120])
        check("복사 버튼 피드백", "복사됨" in cp.inner_text(), cp.inner_text())
        clip = ""
        try:
            clip = pg.evaluate("() => navigator.clipboard.readText()")
        except Exception as exc:
            clip = "READ_FAIL:" + str(exc)[:80]
        check("복사본에 표 구분선 없음", "|---" not in clip and not re.search(r"\|\s*-{2,}", clip), clip[:160])
        check("복사본이 일반 텍스트( · 구분)", " · " in clip and "|" not in clip, clip[:200])
        check("복사본에 본문 포함", "시사회" in clip or "이탈" in clip or "제목" in clip, len(clip))

        # 프로필 이름 → 아바타 첫 글자
        pg.click("#profileBtn")
        pg.wait_for_timeout(400)
        pg.fill("#pf-name", "자취밥상")
        pg.click("#pfSave")
        pg.wait_for_timeout(700)
        av2 = pg.eval_on_selector("#profileBtn", "e => e.textContent.trim()")
        check("채널명을 넣으면 첫 글자 아바타", av2 == "자", av2)
        check("프로필 태그 반영 중", pg.inner_text("#profileTag") == "반영 중", pg.inner_text("#profileTag"))

        # 예전 기록 제목 마이그레이션
        pg.evaluate("""() => {
          const o = JSON.parse(localStorage.getItem('pdstudio.v1') || '{}');
          o.history = [{ id: 'old1', tool: 'script', title: '런다운', ts: new Date().toISOString(), engine: 'local',
                         md: '## 🎬 로그라인 & 기획의도 — 새벽 러닝 3일 만에 그만둔 이유\\n\\n본문' },
                       { id: 'old2', tool: 'shorts', title: '쇼츠 구간 3', ts: new Date().toISOString(), engine: 'local',
                         md: '## 🔥 도파민 구간 3곳\\n\\n본문' },
                       { id: 'old3', tool: 'script', title: '런다운', ts: new Date().toISOString(), engine: 'server',
                         md: '## 🎬 로그라인 & 기획의도\\n\\n| 항목 | 내용 |\\n|---|---|\\n| **로그라인** | 매달 자동으로 빠져나가는 구독료 17건을 모두 해지하고 다시 필요한 것만 골라 등록한 실험 |\\n\\n## 기획의도 (이 편이 끝나고 남길 한 문장)\\n\\n본문' },
                       { id: 'old4', tool: 'script', title: '런다운 · 🎬 로그라인 & 기획의도', ts: new Date().toISOString(), engine: 'server',
                         md: '## 로그라인 & 기획의도\\n\\n| 로그라인 | 기획의도 | 이 편이 버린 뻔한 접근 |\\n|---|---|---|\\n| 월 20만 원 생존자가 마주한 30일간의 식단, 배고픔보다 잔인한 건 결핍의 무게다. | 결핍이 이성을 어디까지 무너뜨리는지 관찰한다. | 20만 원 아끼는 꿀팁 나열 |\\n\\n## 떡밥 설계\\n\\n| 떡밥 | 던지는 타임코드 |\\n|---|---|\\n| 20만 원의 봉인 | 0:15 |' }];
          o.profile = {}; localStorage.setItem('pdstudio.v1', JSON.stringify(o));
        }""")
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1100)
        hist3 = {h.get("id"): h.get("title") for h in pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').history||[]")}
        check("예전 런다운 기록 제목 복구", hist3.get("old1") == "런다운 · 새벽 러닝 3일 만에 그만둔 이유", hist3.get("old1"))
        check("예전 쇼츠 기록 제목 복구", hist3.get("old2") == "쇼츠 · 🔥 도파민 구간 3곳" or str(hist3.get("old2", "")).startswith("쇼츠 · "), hist3.get("old2"))
        old3 = str(hist3.get("old3", ""))
        check("AI 기록은 로그라인에서 제목 복구", old3.startswith("런다운 · ") and "기획의도" not in old3 and "구독료 17건" in old3, old3)
        old4 = str(hist3.get("old4", ""))
        check("표 머리글이 로그라인인 AI 기록도 복구", old4.startswith("런다운 · 월 20만 원 생존자") and "로그라인" not in old4, old4)
        check("오류 0 (마이그레이션 후)", not errs, errs[:3])

        pg.set_viewport_size({"width": 1440, "height": 1000})
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(900)
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v35-desktop.png"), full_page=False)
        ctx.close()
        b.close()


def mobile_checks(base):
    print("\n[4] 모바일 360px — 카드가 바로 보이는가")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 360, "height": 720}, is_mobile=True, has_touch=True,
                            device_scale_factor=2)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1300)
        hero = pg.eval_on_selector(".hero", "e => e.getBoundingClientRect().height")
        check("모바일 히어로 높이 컴팩트(<340)", hero < 340, hero)
        check("모바일 빠른 시작 입력 보임", pg.is_visible("#homeQuickTopic"))
        pg.click("#panel-home [data-idea-jump]")
        pg.wait_for_timeout(450)
        check("모바일 기획 탭은 기획 화면만", pg.is_visible("#panel-ideas") and not pg.is_visible("#panel-home"))
        card_y = pg.eval_on_selector("#ideaGrid .idea-card", "e => e.getBoundingClientRect().top + window.scrollY")
        check("첫 아이디어 카드가 2화면 안(y<1500)", card_y < 1500, card_y)
        check("모바일에서도 세부 조건 토글 보임", pg.is_visible("#ideaAdvToggle"))
        check("모바일 기본은 세부 조건 접힘", pg.evaluate("document.getElementById('ideaAdv').hidden") is True)
        overflow = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check("가로 넘침 없음", overflow <= 1, overflow)
        pg.click("#ideaAdvToggle")
        pg.wait_for_timeout(200)
        check("모바일 토글 펼침", pg.is_visible('#ideaChips [data-idea-chip="무예산 0원"]'))
        check("모바일 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v35-mobile.png"), full_page=False)
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        worker_checks(base)
        desktop_checks(base)
        mobile_checks(base)
    finally:
        httpd.shutdown()
    print("\n" + "=" * 60)
    print("결과: %d 통과 / %d 실패" % (len(passed), len(failed)))
    if failed:
        print("\n실패 목록")
        for n, d in failed:
            print(" - FAIL", n, "→", str(d)[:220])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
