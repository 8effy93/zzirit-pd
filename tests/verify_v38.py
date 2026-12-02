#!/usr/bin/env python3
"""
찌릿PD v3.9 검증 — 메뉴별 페이지 완전 분리 (긴 한 페이지 → 화면 하나만)
① 정적: 버전 3.8 · 17개 패널 · 홈/기획/도구 모음 배치 · 하단탭 매핑 · 레일 항목 · 금칙어/오타/개발용어 0
② 데스크톱: 레일 17개 클릭마다 그 패널 하나만 표시(다른 패널 offsetParent 없음) · 긴 스크롤 없음
③ 하단 탭 6개: 홈·작업실·기획·시사회·썸네일·미션 → 알맞은 패널 하나만
④ '스크롤 이동'이 아니라 '화면 교체'인지: 문서 높이 ≈ 보이는 패널 높이, 다른 도구 DOM이 아래에 붙지 않음
⑤ 창작 본질: 꼬기 5~10번·해외 포맷 5종·클리셰 컷·중복 3중 차단·아이디어 3선 실제 생성
⑥ 모바일 390px: 탭 6개 · 드로어 스크롤로 끝 항목까지 도달 · 가로 넘침 0 · 오류 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v38.py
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
passed, failed = [], []

VIEWS = ["home", "ideas", "toolbox", "channel", "episode", "script", "comments", "format",
         "screening", "series", "collab", "thumbnail", "ocean", "autopsy", "quest", "shorts", "flow"]

TABS = [("home", "panel-home"), ("flow", "panel-flow"), ("ideas", "panel-ideas"),
        ("screening", "panel-screening"), ("thumbnail", "panel-thumbnail"), ("quest", "panel-quest")]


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


# ---------------------------------------------------------------- 정적
def static_checks():
    print("\n[1] 정적 — 버전 · 패널 구조 · 메뉴 매핑")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v3.9", "const APP_VERSION = 'v3.9'" in idx)
    check("푸터 v3.9", 'class="foot-ver">v3.9' in idx)
    check("sw.js zziritpd-3.9.0", "const VERSION = 'zziritpd-3.9.0'" in sw)
    check("_worker.js version 3.8", "version: '3.9'" in wrk)
    check("worker-api.js version 3.8", "version: '3.9'" in api)

    panels = re.findall(r'data-panel="([a-z]+)"', idx)
    check("패널 17개", len(panels) == 17, panels)
    check("패널 키가 모두 다름", len(set(panels)) == len(panels), panels)
    check("17개 뷰가 모두 패널을 가짐", all(v in panels for v in VIEWS), [v for v in VIEWS if v not in panels])
    check("TOOL_META 에 기획·도구 모음", "ideas:     { num: 'ID'" in idx and "toolbox:   { num: 'ALL'" in idx)

    def panel_block(pid):
        m = re.search(r'<section class="panel" id="' + pid + r'".*?</section>\s*(?=<!-- =|<section class="panel"|</main>)', idx, re.S)
        return m.group(0) if m else ""

    home = panel_block("panel-home")
    ideas = panel_block("panel-ideas")
    toolbox = panel_block("panel-toolbox")
    check("홈 패널에 히어로·주제 한 줄 입력", 'class="hero"' in home and 'id="homeQuickTopic"' in home)
    check("홈 패널에 편성 데스크", 'id="deskCard"' in home)
    check("홈 패널에 내 채널 맞추기(프로필·메모리)", 'id="profileStrip"' in home and 'id="homeBrain"' in home)
    check("홈 패널에 아이디어 3선 없음", 'id="todayIdeas"' not in home)
    check("홈 패널에 도구 그리드·최근 작업·보관함 없음",
          'id="toolGrid"' not in home and 'id="recentList"' not in home and 'id="workroom"' not in home)
    check("기획 패널에 오늘의 아이디어 3선", 'id="todayIdeas"' in ideas and 'id="ideaGrid"' in ideas)
    check("기획 패널에 도구 없음", 'id="toolGrid"' not in ideas)
    check("도구 모음 패널에 10개 도구·최근 작업·보관함",
          'id="toolGrid"' in toolbox and 'id="recentList"' in toolbox and 'id="workroom"' in toolbox)
    check("도구 모음 패널에 아이디어 3선 없음", 'id="todayIdeas"' not in toolbox)

    tabbar = idx[idx.index('<nav class="m-tabbar"'):]
    tabbar = tabbar[:tabbar.index("</nav>")]
    tab_keys = re.findall(r'data-nav="([a-z]+)"', tabbar)
    check("하단 탭 6개 매핑(홈·작업실·기획·시사회·썸네일·미션)",
          tab_keys == ["home", "flow", "ideas", "screening", "thumbnail", "quest"], tab_keys)
    check("하단 '기획' 탭은 드로어가 아니라 기획 화면", "data-drawer" not in tabbar)

    rail = idx[idx.index('<aside class="rail"'):]
    rail = rail[:rail.index("</aside>")]
    rail_keys = re.findall(r'class="nav-item" data-nav="([a-z]+)"', rail)
    check("레일에 기획·도구 모음 항목", "ideas" in rail_keys and "toolbox" in rail_keys, rail_keys)
    check("레일 항목 17개", sorted(rail_keys) == sorted(VIEWS), rail_keys)

    drawer = idx[idx.index('<aside class="drawer" id="drawer"'):]
    drawer = drawer[:drawer.index("</aside>")]
    draw_keys = re.findall(r'class="nav-item" data-nav="([a-z]+)"', drawer)
    check("드로어에도 기획·도구 모음 항목", "ideas" in draw_keys and "toolbox" in draw_keys, draw_keys)

    jump = re.search(r"if \(t\.closest\('\[data-idea-jump\]'\)\)\{(.*?)\}", idx, re.S)
    check("'오늘의 아이디어 3선' 버튼은 화면 전환", bool(jump) and "showView('ideas')" in jump.group(1),
          jump.group(1) if jump else "handler 없음")
    check("'오늘의 아이디어 3선' 버튼이 스크롤하지 않음",
          bool(jump) and "scrollIntoView" not in jump.group(1), jump.group(1) if jump else "")
    check("showView 가 세 화면을 다시 그림",
          "if (key === 'home' || key === 'ideas' || key === 'toolbox') renderHome();" in idx)
    check("패널 숨김은 hidden 속성", "$$('[data-panel]').forEach(p => { p.hidden =" in idx)
    check("드로어 메뉴가 길어져도 스크롤", ".drawer .nav{display:flex;flex-direction:column;overflow-y:auto;gap:1px;min-height:0;flex:1 1 auto}" in idx)

    print("\n[2] 정적 — 창작 본질(무에서 유)")
    check("친숙한 소재 5~10번 꼬기", "FL_TWIST_BANK" in idx and "5~10번 꼬기" in idx)
    check("해외 포맷 5종", all(k in idx for k in ["NPC·시점 역전", "극한 하향 제약", "현실 보드게임 룰",
                                                "일상 속 숨은 공학", "60분 현장 딥다이브"]))
    check("클리셰 컷 표", "버린 뻔한 기획" in idx and "왜 버렸나" in idx and "대신 쓴 각도" in idx)
    check("유저 간 중복 3중 차단(서버)", "'angle-dedupe'" in wrk and "'angle-dedupe'" in api and "recent_angles" in wrk)
    check("장르 문법 유지", "'genre-grammar'" in wrk and "genrePromptBlock" in idx)
    check("기획 작업실 4단계 유지", "'four-step-flow'" in wrk and 'id="panel-flow"' in idx)

    print("\n[3] 정적 — 문구 점검")
    for name, txt in (("index.html", idx), ("README.md", open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()),
                      ("worker-api.js", api), ("_worker.js", wrk), ("sw.js", sw)):
        low = txt.lower()
        check("금칙어 0 — " + name, BAN_KO not in txt and BAN_EN not in low)
    typos = re.findall(r"(았|었)였", idx)
    check("오타('~았/었+였') 0건", not typos, typos[:5])
    dev = [w for w in ("localStorage", "캐시 키", "API 키", "JSON.parse", "DOM") if w in home]
    check("홈 화면에 개발 용어 0건", not dev, dev)

    check("업데이트 소식에 v3.9", '<span class="tagv">v3.9</span>' in idx and "메뉴마다 한 화면만" in idx)
    check("업데이트 소식에 v3.7", '<span class="tagv">v3.7</span>' in idx)


# ---------------------------------------------------------------- 워커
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
    print("\n[4] 워커 health 3.8 · 기존 기능 유지")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        h = pg.evaluate(WORKER_JS) or {}
        b.close()
    check("health version 3.8", h.get("version") == "3.9", h.get("version"))
    caps = h.get("capabilities") or []
    check("기존 capability 유지(four-step-flow·genre-grammar·angle-dedupe·progressive-disclosure)",
          all(c in caps for c in ("four-step-flow", "genre-grammar", "angle-dedupe", "progressive-disclosure")), caps)


# ---------------------------------------------------------------- 브라우저
VISIBLE_JS = """() => {
  const vis = [...document.querySelectorAll('[data-panel]')].filter(p => p.offsetParent !== null).map(p => p.id);
  const body = document.body.scrollHeight;
  const panel = vis.length ? document.getElementById(vis[0]).scrollHeight : 0;
  return { vis, body, panel, hash: location.hash,
           overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth };
}"""


def show_only(page, key, panel_id, label):
    st = page.evaluate(VISIBLE_JS)
    check(label + " → 그 화면 하나만", st["vis"] == [panel_id], st["vis"])
    check(label + " → 해시", st["hash"] in ("#" + key, ""), st["hash"])
    # 다른 도구가 아래에 붙어 길어지지 않았는지: 문서 높이가 보이는 패널 + 여백 수준
    extra = st["body"] - st["panel"]
    check(label + " → 다른 화면이 아래에 붙지 않음", extra < 900, {"body": st["body"], "panel": st["panel"]})
    check(label + " → 가로 넘침 없음", st["overflow"] <= 1, st["overflow"])


def desktop_checks(base):
    print("\n[5] 데스크톱 1440 — 레일 17개 · 메뉴마다 그 화면만")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR")
        page = ctx.new_page()
        def api(route):
            route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"},
                          body=json.dumps({"ok": True, "hasKey": False, "version": "3.9", "trends": [], "text": ""}, ensure_ascii=False))
        page.route("https://zzirit-pd-api.8effy93.workers.dev/**", api)
        errs, bad = [], []
        page.on("console", lambda m: errs.append(m.text[:180]) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append(str(e)[:180]))
        page.on("response", lambda r: bad.append((r.status, r.url[-80:])) if r.status >= 400 else None)
        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_timeout(1600)

        st = page.evaluate(VISIBLE_JS)
        check("첫 화면은 홈 하나", st["vis"] == ["panel-home"], st["vis"])
        check("홈은 짧은 시작 화면(문서 높이 < 1600)", st["body"] < 1600, st["body"])
        check("홈에 아이디어 카드가 붙어 있지 않음", page.locator("#panel-home #ideaGrid").count() == 0)
        check("홈에 도구 그리드가 붙어 있지 않음", page.locator("#panel-home #toolGrid").count() == 0)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-home.png"), full_page=False)

        for key in VIEWS:
            page.click('.rail [data-nav="%s"]' % key)
            page.wait_for_timeout(320)
            show_only(page, key, "panel-" + key, "레일 " + key)

        # 홈 히어로의 '오늘의 아이디어 3선' → 기획 화면 (스크롤 아님)
        page.click('.rail [data-nav="home"]')
        page.wait_for_timeout(300)
        page.click("#panel-home [data-idea-jump]")
        page.wait_for_timeout(450)
        st = page.evaluate(VISIBLE_JS)
        check("홈 '오늘의 아이디어 3선' → 기획 화면", st["vis"] == ["panel-ideas"], st["vis"])
        check("기획 화면은 페이지 맨 위에서 시작", page.evaluate("window.scrollY") < 80, page.evaluate("window.scrollY"))
        check("기획 화면에 아이디어 3선 카드", page.locator("#ideaGrid .idea-card").count() == 3)
        check("기획 화면에 클리셰 컷 표", page.locator("#ideaCliche tbody tr").count() == 3)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-ideas.png"), full_page=False)

        # 홈의 '10개 도구 모음' → 도구 화면
        page.click('.rail [data-nav="home"]')
        page.wait_for_timeout(300)
        page.click("#homeNext [data-nav='toolbox']")
        page.wait_for_timeout(400)
        st = page.evaluate(VISIBLE_JS)
        check("홈 '10개 도구 모음' → 도구 화면", st["vis"] == ["panel-toolbox"], st["vis"])
        check("도구 화면에 10개 카드", page.locator("#toolGrid .tool-card").count() == 10)
        check("도구 화면에 보관함", page.locator("#panel-toolbox #workroom").count() == 1)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-toolbox.png"), full_page=False)

        # 도구 카드 → 그 도구 화면만
        page.click('#toolGrid [data-nav="screening"]')
        page.wait_for_timeout(400)
        st = page.evaluate(VISIBLE_JS)
        check("도구 카드 → 시사회 하나만", st["vis"] == ["panel-screening"], st["vis"])

        # 깊은 링크 (새 탭으로 열어 해시부터 시작)
        page2 = ctx.new_page()
        page2.goto(base + "/index.html#toolbox", wait_until="load")
        page2.wait_for_timeout(1400)
        st2 = page2.evaluate(VISIBLE_JS)
        check("주소 #toolbox 로 바로 그 화면", st2["vis"] == ["panel-toolbox"], st2["vis"])
        page2.close()

        # 화면 전환 뒤에도 창작 기능은 그대로
        page.click('.rail [data-nav="ideas"]')
        page.wait_for_timeout(700)
        page.click("#ideasRefresh")
        page.wait_for_timeout(2400)
        check("기획 화면에서 다시 뽑기 → 3선", page.locator("#ideaGrid .idea-card").count() == 3)
        check("다시 뽑아도 한 화면만", page.evaluate(VISIBLE_JS)["vis"] == ["panel-ideas"])

        check("데스크톱 오류 0", not errs, {"errs": errs[:3], "bad": bad[:4]})
        ctx.close()
        b.close()


def mobile_checks(base):
    print("\n[6] 모바일 390px — 하단 탭 6개 · 드로어 끝까지")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        page = ctx.new_page()
        def api(route):
            route.fulfill(status=200, content_type="application/json", headers={"access-control-allow-origin": "*"},
                          body=json.dumps({"ok": True, "hasKey": False, "version": "3.9", "trends": [], "text": ""}, ensure_ascii=False))
        page.route("https://zzirit-pd-api.8effy93.workers.dev/**", api)
        errs = []
        page.on("console", lambda m: errs.append(m.text[:180]) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append(str(e)[:180]))
        page.goto(base + "/index.html", wait_until="load")
        page.wait_for_timeout(1500)

        st = page.evaluate(VISIBLE_JS)
        check("모바일 첫 화면은 홈 하나", st["vis"] == ["panel-home"], st["vis"])
        check("모바일 홈은 짧음(문서 높이 < 1500)", st["body"] < 1500, st["body"])
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-mobile-home.png"), full_page=False)

        for key, pid in TABS:
            page.click('.m-tabbar button[data-nav="%s"]' % key)
            page.wait_for_timeout(420)
            show_only(page, key, pid, "탭 " + key)
            cur = page.get_attribute('.m-tabbar button[data-nav="%s"]' % key, "aria-current")
            check("탭 " + key + " 선택 표시", cur == "true", cur)
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-mobile-tab.png"), full_page=False)

        # 드로어: 마지막 항목(도구 모음)까지 스크롤로 닿는다
        page.click('.m-tabbar button[data-nav="home"]')
        page.wait_for_timeout(300)
        page.click("#mMenuBtn")
        page.wait_for_timeout(350)
        last = page.locator('#drawer [data-nav="toolbox"]')
        last.scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        last.click()
        page.wait_for_timeout(450)
        st = page.evaluate(VISIBLE_JS)
        check("드로어 마지막 항목 → 도구 화면", st["vis"] == ["panel-toolbox"], st["vis"])

        # 스크롤을 끝까지 내려도 다른 도구가 나오지 않는다
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
        st = page.evaluate(VISIBLE_JS)
        check("끝까지 내려도 한 화면만", st["vis"] == ["panel-toolbox"], st["vis"])
        page.click('.m-tabbar button[data-nav="thumbnail"]')
        page.wait_for_timeout(450)
        st = page.evaluate(VISIBLE_JS)
        check("썸네일 탭 → 썸네일 하나만", st["vis"] == ["panel-thumbnail"], st["vis"])
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
        st = page.evaluate(VISIBLE_JS)
        check("썸네일 끝까지 내려도 다른 도구 없음", st["vis"] == ["panel-thumbnail"], st["vis"])

        check("모바일 가로 넘침 없음", st["overflow"] <= 1, st["overflow"])
        check("모바일 오류 0", not errs, errs[:3])
        page.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v38-mobile-thumb.png"), full_page=False)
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
