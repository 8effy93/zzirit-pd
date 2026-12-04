#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.5.1 검증 — 마감 3건
1) 푸터 연결 상태 배지가 상단·사이드바와 같은 문구·점으로 동기화
2) #flow 스크롤 0/300/800/1200에서 고정 단계 바가 우측 미리보기 패널(탭)을 1px도 가리지 않음
3) 설정 모달 버튼 '개인 키 테스트' (개인 키가 비었을 때 안내 문구도 개인 키 기준)

A. 정적 — 버전 4.5.1 · 푸터 배지 마크업 · 미리보기 오프셋 CSS · 버튼 문구 · 금칙어 0건
B. 데스크톱 1280 — 스크롤 4지점 실측(겹침 0·탭 가림 0) + 스크린샷
C. 데스크톱 1440 — 같은 실측 + 푸터/설정 모달 실제 클릭
D. 모바일 390 — 푸터 상태 배지 노출·가로 넘침 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v451.py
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


INDEX = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
WORKER = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
WORKER_API = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
SW = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

SCENES = [
    {"no": i, "start": (i - 1) * 30, "end": i * 30, "t": "%d:00" % i,
     "label": "ACT 1 · 셋업" if i < 8 else "ACT 2 · 반전", "title": "씬 %d" % i,
     "screen": "수납장 클로즈업 %d" % i, "sound": "현장음", "subtitle": "자막 %d" % i,
     "line": "대사 %d — 스크롤을 길게 만드는 문장입니다. 시청자가 지루해지지 않게 호흡을 조절합니다." % i,
     "tension": 5, "act": 1 if i < 8 else 2, "risk": ""}
    for i in range(1, 19)
]
FLOW = {
    "tab": "cue", "title": "자취 5년차가 절대 안 사는 주방템", "material": "주방템", "minutes": 30,
    "genre": "일상·브이로그", "mask": True, "fps": 30, "memo": "메모",
    "scenes": SCENES,
    "acts": [
        {"n": 1, "title": "셋업", "start": 0, "end": 240, "resetHook": "", "plants": [], "status": "done"},
        {"n": 2, "title": "반전", "start": 240, "end": 540, "resetHook": "", "plants": [], "status": "done"},
    ],
}

JS_GEOM = """() => {
  const bar = document.querySelector('#panel-flow .ws-bar');
  const mir = document.querySelector('#flWrap .fl-mirror');
  const wrap = document.querySelector('#flWrap');
  if (!bar || !mir) return {missing: true};
  const br = bar.getBoundingClientRect(), mr = mir.getBoundingClientRect();
  const tabs = [...mir.querySelectorAll('.flm-tabs [role="tab"]')].map(t => {
    const r = t.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const hit = document.elementFromPoint(cx, cy);
    return {txt: t.textContent.trim().slice(0, 12),
            rect: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom)],
            hit: !!(hit && (hit === t || t.contains(hit)))};
  });
  const overlapX = !(br.right <= mr.left || mr.right <= br.left);
  const overlapY = !(br.bottom <= mr.top || mr.bottom <= br.top);
  const barTop = Math.round(br.top), mirTop = Math.round(mr.top);
  return {
    y: Math.round(window.scrollY), bar: [Math.round(br.left), barTop, Math.round(br.right), Math.round(br.bottom)],
    mir: [Math.round(mr.left), mirTop, Math.round(mr.right), Math.round(mr.bottom)],
    overlap: overlapX && overlapY, overlapX, overlapY,
    tabClear: tabs.every(t => t.hit && t.rect[1] >= Math.round(br.bottom)),
    tabs, barBottom: Math.round(br.bottom), mirTop,
    barPos: getComputedStyle(bar).position, barH: Math.round(br.height),
    barVar: getComputedStyle(document.documentElement).getPropertyValue('--zz-bar-h').trim(),
    mirrorOn: wrap.classList.contains('mirror-on'), mirrorTop: getComputedStyle(mir).top
  };
}"""

JS_FOOT = """() => {
  const q = s => document.querySelector(s);
  const foot = q('#footKey'), dot = q('#footKeyDot'), lab = q('#footKeyLabel');
  const fl = q('.app-footer .foot-links');
  return {
    exists: !!foot && !!dot && !!lab,
    label: lab ? lab.textContent.trim() : null,
    dot: dot ? dot.className : null,
    dotBg: dot ? getComputedStyle(dot).backgroundColor : null,
    footOn: foot ? foot.classList.contains('on') : null,
    top: q('#keyLabel') ? q('#keyLabel').textContent.trim() : null,
    topDot: q('#keyDot') ? q('#keyDot').className : null,
    drawer: q('#drawerKeyLabel') ? q('#drawerKeyLabel').textContent.trim() : null,
    links: fl ? [...fl.querySelectorAll('button')].map(b => b.textContent.trim()) : [],
    footerText: q('.app-footer') ? q('.app-footer').textContent.replace(/\\s+/g, ' ') : '',
    footBottom: foot ? Math.round(foot.getBoundingClientRect().bottom) : null,
    vh: window.innerHeight,
    overflow: document.documentElement.scrollWidth - window.innerWidth
  };
}"""


def static_checks():
    print("\n[A] 정적 — 버전 4.5.1 · 푸터·미리보기·개인 키 문구")
    check("APP_VERSION v4.5.1", "const APP_VERSION = 'v4.5.1'" in INDEX)
    check("푸터 v4.5.1", 'class="foot-ver">v4.5.1' in INDEX)
    check("sw zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in SW)
    check("_worker.js version 4.5.1", "version: '4.5.1'" in WORKER)
    check("worker-api.js version 4.5.1", "version: '4.5.1'" in WORKER_API)
    for cap in ("footer-status-sync", "mirror-sticky-below-bar", "personal-key-test-label"):
        check("capability " + cap, ("'%s'" % cap) in WORKER and ("'%s'" % cap) in WORKER_API)

    # 1. 푸터 상태 배지
    check("푸터 상태 배지 마크업", 'id="footKey"' in INDEX and 'id="footKeyDot"' in INDEX and 'id="footKeyLabel"' in INDEX)
    check("푸터 배지 기본 문구 = 내장 엔진 사용 중",
          re.search(r'id="footKeyLabel"[^>]*>내장 엔진 사용 중<', INDEX) is not None)
    check("푸터 배지가 상단과 같은 문구를 쓴다",
          "fLabel.textContent = srv ? '서버 AI 연결됨' : hasKey ? 'Gemini 키 연결됨' : '내장 엔진 사용 중'" in INDEX)
    check("푸터 점도 상태 동기화", "fDot.className = 'dot ' + (on ? 'on' : '')" in INDEX)
    check("푸터 배지 클릭 = 엔진 설정", "footKeyBtn.addEventListener('click'" in INDEX and "openSettings" in INDEX)
    foot_links = INDEX[INDEX.index('<div class="foot-links">'):INDEX.index('</div>', INDEX.index('<div class="foot-links">'))]
    check("푸터 링크에 '오프라인 상태' 배지 없음", "오프라인 상태" not in foot_links, foot_links[:300])
    check("오프라인 캐시 버튼은 '오프라인 준비'로 구분", "오프라인 준비" in foot_links)

    # 2. 미리보기 오프셋
    rules = re.findall(r"\.fl-wrap\.mirror-on \.fl-mirror\{([^}]*)\}", INDEX)
    rule = next((r for r in rules if "position:sticky" in r), "")
    check("미리보기 sticky 규칙 존재", bool(rule), rule[:120])
    check("미리보기 top = 머리글 + 단계 바 높이 + 여백",
          "var(--zz-bar-h" in rule and rule.count("8px") >= 2, rule[:300])
    check("미리보기 높이도 바 높이만큼 줄임", "max-height:calc(100vh" in rule and "var(--zz-bar-h" in rule, rule[:300])
    check("단계 바 높이 실측 함수", "function syncWsBarHeight(" in INDEX and "setProperty('--zz-bar-h'" in INDEX)
    check("단계 바 렌더·리사이즈 때 재측정",
          "syncWsBarHeight();" in INDEX and "renderWsState" in INDEX)

    # 3. 개인 키 테스트
    check("설정 버튼 '개인 키 테스트'", 'id="testKey" type="button"' in INDEX and ">개인 키 테스트</button>" in INDEX)
    check("'연결 테스트' 버튼 문구 없음", ">연결 테스트</button>" not in INDEX)
    check("개인 키 비었을 때 안내도 개인 키 기준",
          "개인 키를 먼저 붙여넣어 주세요" in INDEX and "서버 AI는 키 없이도" in INDEX)

    for name, text in (("index", INDEX), ("_worker", WORKER), ("worker-api", WORKER_API), ("sw", SW)):
        check("%s 금칙어 0건" % name, "피클" not in text and "pickle" not in text.lower())
        check("%s 실제 키 리터럴 0건" % name, re.search(r"AIza[0-9A-Za-z_\-]{35}", text) is None)

    check("업데이트 소식 v4.5.1 블록", 'tagv">v4.5.1' in INDEX and "미리보기 가림 0" in INDEX)
    check("업데이트 소식 v4.5 이력 유지", 'tagv">v4.5' in INDEX)


def geom_case(browser, base, w, h, tag):
    print("\n[%s] %dx%d — 스크롤 0/300/800/1200 미리보기 겹침 실측" % (tag, w, h))
    ctx = browser.new_context(viewport={"width": w, "height": h})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({"flow": FLOW})))
    pg.goto(base + "/index.html#flow", wait_until="load")
    pg.wait_for_timeout(900)
    check(tag + " 기획 작업실 진입", pg.is_visible("#panel-flow"))
    check(tag + " 미러 ON", pg.evaluate("() => document.querySelector('#flWrap').classList.contains('mirror-on')"))

    g0 = pg.evaluate(JS_GEOM)
    check(tag + " 단계 바 높이 변수(px)", str(g0.get("barVar", "")).endswith("px") and int(g0.get("barVar", "0px")[:-2]) > 0, g0)

    doc_h = pg.evaluate("() => document.documentElement.scrollHeight")
    max_y = max(0, doc_h - h)
    for off in (0, 300, 800, 1200):
        y_target = min(off, max_y)
        pg.evaluate("window.scrollTo(0, %d)" % y_target)
        pg.wait_for_timeout(280)
        g = pg.evaluate(JS_GEOM)
        y = g.get("y")
        check(tag + " 스크롤 %d 실측" % off, abs(y - y_target) <= 2, [y, y_target])
        check(tag + " 단계 바·미리보기 겹침 0 @%d" % y, g.get("overlap") is False, g)
        check(tag + " 미리보기 탭 위 1px도 안 가림 @%d" % y, g.get("tabClear"),
              [g.get("barBottom"), g.get("mirTop"), g.get("tabs")])
        check(tag + " 탭 3개 모두 클릭 가능 @%d" % y, len(g.get("tabs") or []) == 3 and all(t["hit"] for t in g["tabs"]),
              g.get("tabs"))
        if y_target > 0:
            check(tag + " 바가 화면 위에 붙음 @%d" % y, g.get("barPos") == "sticky" and g["bar"][1] >= 0, g.get("bar"))
            check(tag + " 미리보기 top이 바 아래 @%d" % y, g.get("mirTop", 0) >= g.get("barBottom", 0), g)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-%s-scroll%d.png" % (tag, off)))
    check(tag + " 가로 넘침 0", pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 2)
    check(tag + " JS 오류 0", not errs, errs[:2])
    ctx.close()


def footer_settings_case(browser, base):
    print("\n[C] 데스크톱 1440 — 푸터 상태 동기화 · 설정 '개인 키 테스트'")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({"flow": FLOW})))
    pg.goto(base + "/index.html#home", wait_until="load")
    pg.wait_for_timeout(900)

    # 홈 — 내장 엔진 상태
    pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg.wait_for_timeout(350)
    f = pg.evaluate(JS_FOOT)
    check("푸터 배지 존재·노출", f.get("exists") and f.get("footBottom", 0) <= f.get("vh", 0) + 2, f)
    check("푸터·상단·사이드바 문구 일치(내장 엔진)",
          f.get("label") == f.get("top") == f.get("drawer") == "내장 엔진 사용 중", f)
    check("푸터·상단 점 상태 일치", f.get("dot") == f.get("topDot"), f)
    check("푸터에 '오프라인 상태' 없음", "오프라인 상태" not in f.get("footerText", ""), f.get("footerText", "")[:300])
    check("푸터 '오프라인 준비' 버튼 유지", any("오프라인 준비" in x for x in f.get("links", [])), f.get("links"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-footer-home.png"))

    # #flow 아래쪽 푸터도 같은 상태
    pg.goto(base + "/index.html#flow", wait_until="load")
    pg.wait_for_timeout(900)
    pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg.wait_for_timeout(400)
    f4 = pg.evaluate(JS_FOOT)
    check("#flow 푸터도 상단과 같은 문구", f4.get("label") == f4.get("top"), f4)
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-footer-flow.png"))

    # 푸터 배지 → 설정 모달
    pg.evaluate("() => document.querySelector('#footKey').click()")
    pg.wait_for_timeout(400)
    check("푸터 배지 클릭 → 설정 열림", pg.evaluate("() => document.querySelector('#settingsModal').hidden") is False)
    btn = pg.evaluate("() => document.querySelector('#testKey') ? document.querySelector('#testKey').textContent.trim() : null")
    check("설정 버튼 '개인 키 테스트'", btn == "개인 키 테스트", btn)
    pg.evaluate("() => { const i = document.querySelector('#apiKey'); if (i) i.value = ''; document.querySelector('#testKey').click(); }")
    pg.wait_for_timeout(250)
    st = pg.evaluate("() => document.querySelector('#settingsStatus').textContent.trim()")
    check("개인 키 없이 누르면 개인 키 기준 안내",
          "개인 키를 먼저 붙여넣어 주세요" in st and "서버 AI는 키 없이도" in st, st)
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-settings-personal-key.png"))

    check("JS 오류 0 (푸터·설정)", not errs, errs[:2])
    ctx.close()

    # 서버 AI 연결됨 — /api/generate(GET)가 hasKey:true를 돌려주는 실제 감지 경로
    print("\n[C2] 서버 AI 연결 감지 → 푸터까지 동기화")
    ctx2 = browser.new_context(viewport={"width": 1440, "height": 900})
    pg2 = ctx2.new_page()
    errs2 = []
    pg2.on("pageerror", lambda e: errs2.append(str(e)[:200]))
    pg2.route("**/api/generate*", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"ok": True, "hasKey": True, "aiKeys": 2})))
    pg2.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({"flow": FLOW})))
    pg2.goto(base + "/index.html?server=1#home", wait_until="load")
    pg2.wait_for_timeout(1200)
    pg2.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg2.wait_for_timeout(300)
    f2 = pg2.evaluate(JS_FOOT)
    check("서버 AI 연결 시 푸터도 '서버 AI 연결됨'",
          f2.get("label") == f2.get("top") == f2.get("drawer") == "서버 AI 연결됨", f2)
    check("서버 AI 연결 시 푸터 점 초록", "on" in (f2.get("dot") or "") and f2.get("footOn") is True, f2)
    check("서버 AI 연결 시 푸터 점 실제 초록색", f2.get("dotBg") not in (None, "rgba(0, 0, 0, 0)") and f2.get("dotBg") != f.get("dotBg"), [f.get("dotBg"), f2.get("dotBg")])
    check("서버 AI 연결 시 상단 점도 초록", "on" in (f2.get("topDot") or ""), f2)
    # 서버 AI가 연결돼 있어도 설정 버튼은 '개인 키 테스트' 그대로
    pg2.evaluate("() => document.querySelector('#engineChip').click()")
    pg2.wait_for_timeout(350)
    btn2 = pg2.evaluate("() => document.querySelector('#testKey').textContent.trim()")
    check("서버 AI 연결 상태에서도 버튼은 '개인 키 테스트'", btn2 == "개인 키 테스트", btn2)
    pg2.evaluate("() => document.querySelector('#testKey').click()")
    pg2.wait_for_timeout(200)
    st2 = pg2.evaluate("() => document.querySelector('#settingsStatus').textContent.trim()")
    check("서버 AI 연결 + 개인 키 없음 안내", "개인 키를 먼저 붙여넣어 주세요" in st2 and "서버 AI는 키 없이도" in st2, st2)
    pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-footer-server-ai.png"))
    check("JS 오류 0 (서버 AI)", not errs2, errs2[:2])
    ctx2.close()

    # 개인 키만 있는 상태 — 저장된 설정으로 재기동
    print("\n[C3] 개인 키 연결 → 푸터 문구")
    ctx3 = browser.new_context(viewport={"width": 1440, "height": 900})
    pg3 = ctx3.new_page()
    pg3.route("**generativelanguage.googleapis.com**", lambda route: route.abort())
    pg3.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({
        "flow": FLOW, "settings": {"apiKey": "AIzaTESTONLY", "model": "gemini-3.1-flash-lite"}})))
    pg3.goto(base + "/index.html#home", wait_until="load")
    pg3.wait_for_timeout(1000)
    pg3.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg3.wait_for_timeout(300)
    f3 = pg3.evaluate(JS_FOOT)
    check("개인 키 상태 푸터 문구", f3.get("label") == f3.get("top") == f3.get("drawer") == "Gemini 키 연결됨", f3)
    check("개인 키 상태 점 초록", "on" in (f3.get("dot") or ""), f3)
    ctx3.close()


def mobile_case(browser, base):
    print("\n[D] 모바일 390 — 푸터 상태 배지")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto(base + "/index.html#home", wait_until="load")
    pg.wait_for_timeout(900)
    pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg.wait_for_timeout(400)
    f = pg.evaluate(JS_FOOT)
    check("모바일 푸터 배지 존재", f.get("exists"), f)
    check("모바일 푸터·상단 문구 일치", f.get("label") == f.get("top"), f)
    check("모바일 푸터 배지 화면 안", f.get("footBottom", 1e9) <= f.get("vh", 0) + 2, f)
    check("모바일 가로 넘침 0", f.get("overflow", 99) <= 2, f)
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v451-mobile-footer.png"))
    check("모바일 JS 오류 0", not errs, errs[:2])
    ctx.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            geom_case(browser, base, 1280, 800, "desktop1280")
            geom_case(browser, base, 1440, 900, "desktop1440")
            footer_settings_case(browser, base)
            mobile_case(browser, base)
            browser.close()
        print("\n" + "=" * 60)
        print("PASS %d · FAIL %d" % (len(passed), len(failed)))
        if failed:
            for n, d in failed:
                print("  ✗", n, "→", str(d)[:300])
            raise SystemExit(1)
        print("ALL PASS")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
