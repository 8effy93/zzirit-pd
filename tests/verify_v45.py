#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.5 검증 — 단계 바가 고정(sticky)된 상태에서도 하위 탭이 바로 전환 ·
옛 번호·개발 용어 자투리 0건 · 홈 도구 카드 번호 접두사 제거

A. 정적 — 버전 4.5 · sticky 레이어(z-index·pointer-events) · 머리글 높이 실측 · 자투리 0건
B. 데스크톱 1280 — 여러 스크롤 위치에서 탭 가림 0 · sticky 상태 4탭 클릭 전환 · 바 밑에서 시작
C. 모바일 390 — 같은 조건 + 가로 넘침 0
D. 단계 칩·시사회/썸네일 하위 칩 — sticky 상태 클릭 전환

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v45.py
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


def live_ui(html):
    """화면에 실제로 보이는 영역만 남긴다 (업데이트 소식의 옛 버전 기록·코드 주석 제외).

    주석은 줄 단위로만 걷어낸다 — HTML 안에 낱개로 들어 있는 /* 문자와
    짝이 맞지 않아 통째로 지워지는 일을 막는다.
    """
    a = html.index('<div class="modal-back" id="newsModal"')
    b = html.index('<!-- ============ SHARE PLAN')
    out = html[:a] + html[b:]
    kept, in_c = [], False
    for line in out.split("\n"):
        st = line.strip()
        if in_c:
            if "*/" in st:
                in_c = False
            continue
        if st.startswith("/*"):
            if "*/" not in st:
                in_c = True
            continue
        if st.startswith("//"):
            continue
        kept.append(line)
    return "\n".join(kept)


# 스크롤을 길게 만들 씬 18개 — sticky 상태에서 탭을 누르는 시나리오
STICKY_SCENES = [
    {"no": i, "start": (i - 1) * 30, "end": i * 30, "t": "%d:00" % i,
     "label": "ACT 1 · 셋업" if i < 8 else "ACT 2 · 반전", "title": "씬 %d" % i,
     "screen": "수납장 클로즈업 %d" % i, "sound": "현장음", "subtitle": "자막 %d" % i,
     "line": "대사 %d — 스크롤을 길게 만드는 문장입니다. 시청자가 지루해지지 않게 호흡을 조절합니다." % i,
     "tension": 5, "act": 1 if i < 8 else 2, "risk": ""}
    for i in range(1, 19)
]
STICKY_FLOW = {
    "tab": "cue", "title": "자취 5년차가 절대 안 사는 주방템", "material": "주방템", "minutes": 30,
    "genre": "일상·브이로그", "mask": True, "fps": 30, "memo": "메모",
    "scenes": STICKY_SCENES,
    "acts": [
        {"n": 1, "title": "셋업", "start": 0, "end": 240, "resetHook": "", "plants": [], "status": "done"},
        {"n": 2, "title": "반전", "start": 240, "end": 540, "resetHook": "", "plants": [], "status": "done"},
    ],
}

JS_BAR = """() => {
  const bar = document.querySelector('#panel-flow .ws-bar');
  const cs = getComputedStyle(bar);
  const r = bar.getBoundingClientRect();
  const vis = e => e && getComputedStyle(e).display !== 'none' && e.getBoundingClientRect().height > 0;
  const hd = vis(document.querySelector('.m-header')) ? document.querySelector('.m-header') : document.querySelector('.topbar');
  return {z: parseInt(cs.zIndex, 10), pe: cs.pointerEvents, pos: cs.position, top: cs.top,
          headVar: getComputedStyle(document.documentElement).getPropertyValue('--zz-head-h').trim(),
          bar: [Math.round(r.top), Math.round(r.bottom)],
          headBottom: hd ? Math.round(hd.getBoundingClientRect().bottom) : 0,
          y: Math.round(window.scrollY), vh: window.innerHeight};
}"""

JS_HIT = """() => {
  const out = [];
  document.querySelectorAll('#panel-flow .ws-bar .fl-tab, #panel-flow .ws-bar .ws-step').forEach(el => {
    const r = el.getBoundingClientRect();
    const t = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    out.push({k: el.getAttribute('data-fltab') || el.getAttribute('data-ws-view'),
              hit: !!(t && (t === el || el.contains(t))), over: t ? t.tagName + '.' + (t.className || '') : null});
  });
  return out;
}"""

JS_AFTER = """(k) => {
  const body = document.querySelector('#flBody [data-flbody="' + k + '"]');
  const bar = document.querySelector('#panel-flow .ws-bar');
  if (!body) return {missing: true};
  const rb = bar.getBoundingClientRect(), rbody = body.getBoundingClientRect();
  const tab = document.querySelector('#panel-flow .fl-tab[data-fltab="' + k + '"]');
  return {vis: !body.hidden, sel: tab ? tab.getAttribute('aria-selected') : null,
          bodyTop: Math.round(rbody.top), barBottom: Math.round(rb.bottom),
          y: Math.round(window.scrollY), vh: window.innerHeight};
}"""


def static_checks():
    print("\n[A] 정적 — 버전 4.5 · sticky 레이어 · 자투리 0건")
    check("APP_VERSION v4.5", "const APP_VERSION = 'v4.5.1'" in INDEX)
    check("푸터 v4.5", 'class="foot-ver">v4.5.1' in INDEX)
    check("sw zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in SW)
    check("_worker.js version 4.5", "version: '4.5.1'" in WORKER)
    check("worker-api.js version 4.5", "version: '4.5.1'" in WORKER_API)
    check("capability sticky-tab-fix", "'sticky-tab-fix'" in WORKER and "'sticky-tab-fix'" in WORKER_API)
    check("capability creator-words-v45", "'creator-words-v45'" in WORKER and "'creator-words-v45'" in WORKER_API)
    for name, text in (("index", INDEX), ("_worker", WORKER), ("worker-api", WORKER_API), ("sw", SW)):
        check("%s 금칙어 0건" % name, "피클" not in text and "pickle" not in text.lower())
        check("%s 실제 키 리터럴 0건" % name, re.search(r"AIza[0-9A-Za-z_\-]{35}", text) is None)

    # 업데이트 소식 — v4.5 블록이 맨 위에 있고 이력은 남는다
    check("업데이트 소식 v4.5 블록", 'tagv">v4.5' in INDEX and "단계 바 클릭 수정" in INDEX)
    check("업데이트 소식 v4.5 요약", "v4.5 — 단계 바가 고정된 상태에서도 하위 탭이 바로 전환됩니다" in INDEX)
    check("업데이트 소식 v4.4 이력 유지", 'tagv">v4.4' in INDEX)

    # sticky 바 — 레이어·클릭·머리글 실측
    m = re.search(r'body\[data-tab="workspace"\] \.ws-bar\{([^}]*)\}', INDEX)
    rule = m.group(1) if m else ""
    zm = re.search(r"z-index:(\d+)", rule)
    check("sticky 바 규칙 존재", bool(rule), rule[:80])
    check("sticky 바 z-index 40 이상", bool(zm) and int(zm.group(1)) >= 40, rule[:160])
    check("sticky 바 pointer-events auto", "pointer-events:auto" in rule, rule[:160])
    check("sticky 바 isolation", "isolation:isolate" in rule, rule[:160])
    check("sticky 바 top = 머리글 실측 + 간격",
          "top:calc(var(--zz-head-h,var(--topbar-h)) + 8px)" in rule, rule[:160])
    check("바 안 칩 pointer-events auto",
          ".ws-bar .ws-step,.ws-bar .ws-sub button,.ws-bar .fl-tab{pointer-events:auto}" in INDEX)
    check("바 안 묶음 z-index 1", ".ws-bar .ws-steps,.ws-bar .ws-sub,.ws-bar .fl-tabs{position:relative;z-index:1;pointer-events:auto}" in INDEX)
    check("모바일 sticky top 실측 반영", "top:calc(var(--zz-head-h,var(--topbar-h)) + 6px)" in INDEX)
    check("머리글 높이 실측 함수", "function syncHeadHeight(" in INDEX and "setProperty('--zz-head-h'" in INDEX)
    check("탭 전환 후 바 밑에서 시작", "function flKeepTabInView(" in INDEX and
          "scroll-margin-top:calc(var(--zz-head-h,var(--topbar-h)) + 92px)" in INDEX)
    check("예전 작업대 맨 위 스크롤 제거", "if (wrap && wrap.scrollIntoView)" not in INDEX)
    check("머리글 높이 재측정 연결", "window.addEventListener('resize', syncHeadHeight)" in INDEX and
          "orientationchange" in INDEX and "syncHeadHeight();" in INDEX)

    # 자투리 — 화면에 실제로 보이는 영역 기준 0건
    live = live_ui(INDEX)
    leftovers = [
        ("01 기획", "칩 01 기획"),
        ("03 시사회", "칩 03 시사회"),
        ("06 썸네일", "칩 06 썸네일"),
        ("01~05", "01~05 표기"),
        ("02 촬영 순서표는", "옛 02 배너"),
        ("03 미리보기·대본은", "옛 03 배너"),
        ("04 촬영 준비·저장은", "옛 04 배너"),
        ("02 촬영 순서표에서", "옛 02 안내"),
        ("S 런다운", "S 런다운 약어"),
        ("공개 API로는", "공개 API 문구"),
        ("chart=mostPopular", "차트 파라미터"),
        ("API가 실패하면", "API 실패 문구"),
    ]
    for bad, name in leftovers:
        hits = [l.strip()[:120] for l in live.split("\n") if bad in l][:2]
        check("자투리 없음 — " + name, bad not in live, hits)

    check("런다운 인계표 번호 접두사 없음",
          "갈증 레이더·시사회·썸네일·해부" in live and "'| 03 가상 시청자 시사회 |'" not in live and
          "'| 01 갈증 레이더 |'" not in live and "'| 06 썸네일 배틀룸 |'" not in live)
    check("홈 도구 카드 숫자 접두사 제거", "'<span class=\"n\">' + m.num" not in INDEX and ".ht-card .n{" not in INDEX)
    check("홈 섹션 번호 배지 제거", 'class="hs-n"' not in INDEX)
    check("도구함 링크 조사 붙임", '<button type="button" data-nav="toolbox"><b>AI 기획 도구함</b></button>을 쓰세요.' in INDEX)
    check("도구함 링크 뒤 공백 없음", "</b></button> 을" not in INDEX)

    # 바뀐 이름이 화면에 그대로 있는지 (지우다 만 것이 아닌지)
    for ok, name in [("아이디어 뽑기", "탭 이름 아이디어 뽑기"), ("촬영 순서표", "탭 이름 촬영 순서표"),
                     ("미리보기·대본", "탭 이름 미리보기·대본"), ("촬영 준비·저장", "탭 이름 촬영 준비·저장")]:
        check("유지 — " + name, ok in live)


def sticky_case(browser, base, w, h, mob, tag):
    print("\n[%s] %dx%d — sticky 상태 탭 전환" % (tag, w, h))
    ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=mob, has_touch=mob)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    seed = json.dumps({"flow": STICKY_FLOW})
    pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(seed))
    pg.goto(base + "/index.html#flow", wait_until="load")
    pg.wait_for_timeout(800)
    check(tag + " 기획 작업실 진입", pg.is_visible("#panel-flow"),
          pg.evaluate("() => document.body.getAttribute('data-view')"))

    st = pg.evaluate(JS_BAR)
    check(tag + " sticky 바 position sticky", st["pos"] == "sticky", st)
    check(tag + " sticky 바 z-index 40 이상", st["z"] >= 40, st)
    check(tag + " sticky 바 pointer-events auto", st["pe"] == "auto", st)
    check(tag + " 머리글 높이 변수(px)", st["headVar"].endswith("px"), st)

    doc_h = pg.evaluate("() => document.documentElement.scrollHeight")
    max_y = max(0, doc_h - h)
    offsets = [0, 260, 620, 980, 1400, max_y]
    for off in offsets:
        pg.evaluate("window.scrollTo(0, %d)" % min(off, max_y))
        pg.wait_for_timeout(180)
        y = pg.evaluate("() => Math.round(window.scrollY)")
        s2 = pg.evaluate(JS_BAR)
        hit = pg.evaluate(JS_HIT)
        bad = [x for x in hit if not x["hit"]]
        check(tag + " 탭·단계 칩 가림 없음 @%d" % y, (not bad) and len(hit) >= 4, [bad, len(hit)])
        if y > 0:
            check(tag + " 바가 머리글 밑에 붙음 @%d" % y, s2["bar"][0] >= s2["headBottom"] - 1, [s2])
            check(tag + " 바가 화면 안 @%d" % y, 0 <= s2["bar"][0] and s2["bar"][1] <= s2["vh"], [s2])

    # 깊이 스크롤한 sticky 상태에서 실제 클릭
    pg.evaluate("window.scrollTo(0, %d)" % min(1200, max_y))
    pg.wait_for_timeout(250)
    for key in ["preview", "shoot", "cue", "idea"]:
        box = pg.evaluate(
            "() => { const el = document.querySelector('#panel-flow .fl-tab[data-fltab=\"%s\"]');"
            "const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }" % key)
        pg.mouse.click(box[0], box[1])
        pg.wait_for_timeout(650)
        res = pg.evaluate(JS_AFTER, key)
        check(tag + " sticky 상태 %s 클릭 전환" % key, res.get("vis") and res.get("sel") == "true", res)
        check(tag + " %s 바뀐 화면이 바 밑에서 시작" % key,
              res.get("bodyTop", 0) >= res.get("barBottom", 0) - 2 and res.get("bodyTop", 1e9) < res.get("vh", 0),
              res)
        # 다시 깊이 스크롤해 다음 탭도 sticky 상태에서 누른다
        pg.evaluate("window.scrollTo(0, %d)" % min(1200, max_y))
        pg.wait_for_timeout(220)

    # 상태 칩 — sticky 상태에서 다음 단계로 이동
    pg.evaluate("window.scrollTo(0, %d)" % min(1000, max_y))
    pg.wait_for_timeout(220)
    step = pg.evaluate(
        "() => { const el = document.querySelector('#panel-flow .ws-bar .ws-step[data-ws-view=\"script\"]');"
        "const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }")
    pg.mouse.click(step[0], step[1])
    pg.wait_for_timeout(650)
    check(tag + " sticky 상태 단계 칩(런다운) 이동", pg.is_visible("#panel-script"),
          pg.evaluate("() => document.body.getAttribute('data-view')"))

    # 나머지 단계 칩도 sticky 상태에서 눌린다 (실험실 도구는 탭 전환이 함께 일어난다)
    for view, panel in [("screening", "#panel-screening"), ("episode", "#panel-episode")]:
        pg.evaluate("() => { const b = document.querySelector('.ztab[data-tab=\"workspace\"]') || document.querySelector('.m-tabbar button[data-tab=\"workspace\"]'); if (b) b.click(); }")
        pg.wait_for_timeout(450)
        pg.evaluate("window.scrollTo(0, %d)" % min(900, max_y))
        pg.wait_for_timeout(220)
        box = pg.evaluate("""(v) => { const el = document.querySelector('#panel-flow .ws-bar .ws-step[data-ws-view="' + v + '"]');
          if (!el) return null; const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }""", view)
        check(tag + " 단계 칩 %s 위치" % view, bool(box), box)
        if box:
            pg.mouse.click(box[0], box[1])
            pg.wait_for_timeout(600)
            check(tag + " sticky 상태 단계 칩 %s 전환" % view, pg.is_visible(panel),
                  pg.evaluate("() => document.body.getAttribute('data-view')"))

        pg.evaluate("() => { const b = document.querySelector('.ztab[data-tab=\"workspace\"]') || document.querySelector('.m-tabbar button[data-tab=\"workspace\"]'); if (b) b.click(); }")
    pg.wait_for_timeout(500)
    check(tag + " 가로 넘침 없음", pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 2)
    pg.evaluate("window.scrollTo(0, %d)" % min(900, max_y))
    pg.wait_for_timeout(250)
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v45-sticky-%s.png" % ("mobile" if mob else "desktop")))
    check(tag + " JS 오류 0", not errs, errs[:2])
    ctx.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            sticky_case(browser, base, 1280, 800, False, "데스크톱")
            sticky_case(browser, base, 390, 844, True, "모바일")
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
