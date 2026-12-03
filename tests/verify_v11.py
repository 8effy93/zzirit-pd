#!/usr/bin/env python3
"""
찌릿PD v1.1 검증 — 피드백 반영(진행 바 · 10개 도구 · 이어쓰기) 확인
실행:  LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v11.py
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.environ.get("ZZIRIT_SHOT_DIR") and os.path.join(os.environ["ZZIRIT_SHOT_DIR"], "zzirit-pd-v1.1-local.png") or os.path.abspath(os.path.join(ROOT, "..", "..", "downloads", "zzirit-pd-v1.1-local.png"))

passed, failed = [], []


def check(name, cond, detail=""):
    if cond:
        passed.append(name)
        print("  PASS  " + name)
    else:
        failed.append((name, detail))
        print("  FAIL  " + name + ("  → " + str(detail) if detail else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def start_server():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


SERVER_TEXT = ("# 서버 AI 응답\n\n## 빈틈 주제\n\n### 전기요금 폭탄 피하는 야간 충전\n\n"
               + ("대사 한 줄입니다. " * 45) + "\n\n## 다음 액션\n\n- 첫째\n- 둘째\n")


def main():
    global SHOT
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html" % port
    console_errors, page_errors, bad_responses = [], [], []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR",
                                  permissions=["clipboard-read", "clipboard-write"])
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: bad_responses.append((r.status, r.url)) if r.status >= 400 else None)

        print("\n[1] 홈 · 10개 도구 한눈에 · 버전 표기")
        page.goto(base, wait_until="load")
        page.wait_for_timeout(700)
        check("tool cards = 10", page.locator("#toolGrid .tool-card").count() == 10,
              page.locator("#toolGrid .tool-card").count())
        check("tool card numbering removed (v4.4 배지 정리)",
              page.locator("#toolGrid .tc-num").count() == 0)
        check("tool card order kept",
              page.eval_on_selector_all("#toolGrid .tool-card", "els=>els.map(e=>e.dataset.nav)") ==
              ["comments", "format", "screening", "series", "collab", "thumbnail", "ocean", "autopsy", "quest", "shorts"])
        import re as _re
        # v3.2: 첫 화면을 차지하던 버전 배너는 없애고, 버전은 푸터·업데이트 소식 모달에서 확인한다
        check("first screen has no version banner", page.locator("#verStrip").count() == 0)
        check("footer version v3.x", bool(_re.search(r"v4\.\d", page.locator(".foot-ver").inner_text())))

        page.click(".foot-links [data-news]")
        page.wait_for_timeout(300)
        check("news modal opens", page.locator("#newsModal").is_visible())
        news = page.locator("#newsModal").inner_text()
        check("news lists v1.1 changes", "v1.1" in news and "생성 중 진행 바" in news and "60초" in news)
        check("news lists 10 tools", page.locator("#newsTools span").count() == 10)
        check("news keeps v1.1 history", "v1.1" in news and "핵심 5종" in news)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check("news modal closes on Esc", not page.locator("#newsModal").is_visible())

        page.keyboard.press("Control+k")
        page.wait_for_timeout(250)
        page.fill("#paletteInput", "업데이트")
        page.wait_for_timeout(150)
        check("palette has update entry", "업데이트 소식" in page.locator("#paletteList").inner_text())
        page.keyboard.press("Escape")

        print("\n[2] 생성 중 진행 바 (AI 7초 지연 모의)")
        ai_page = ctx.new_page()
        ai_errors = []
        ai_page.on("console", lambda m: ai_errors.append(m.text) if m.type == "error" else None)
        ai_page.on("pageerror", lambda e: ai_errors.append(str(e)))

        def slow(route):
            if route.request.method == "GET":
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"ok": True, "hasKey": True}))
            ai_page.wait_for_timeout(7000)
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": SERVER_TEXT, "model": "gemini-flash-latest"}))

        ai_page.route("**/api/generate*", slow)
        ai_page.goto(base + "?server=1", wait_until="load")
        ai_page.wait_for_timeout(500)
        check("server AI detected", "서버 AI" in ai_page.locator("#engineChipTxt").inner_text())
        ai_page.click(".nav-item[data-nav='comments']")
        ai_page.wait_for_timeout(200)
        ai_page.click("#panel-comments [data-sample]")
        ai_page.click("#panel-comments [data-submit]")
        ai_page.wait_for_timeout(400)
        check("progress bar appears", ai_page.locator("#panel-comments .gen-progress").count() == 1)
        check("progress has 3 stages", ai_page.locator("#panel-comments .gp-steps li").count() == 3)
        check("progress bar is thin (3px)", ai_page.eval_on_selector(
            "#panel-comments .gp-track", "e => getComputedStyle(e).height") == "3px",
            ai_page.eval_on_selector("#panel-comments .gp-track", "e => getComputedStyle(e).height"))
        eta = ai_page.inner_text("#panel-comments .gp-eta")
        check("ETA shown (5~20초)", "5~20초" in eta, eta)
        elapsed1 = float(ai_page.inner_text("#panel-comments .gp-elapsed").replace("초", ""))
        w1 = float(ai_page.eval_on_selector("#panel-comments .gp-track i", "e => parseFloat(e.style.width)"))
        check("elapsed clock running", elapsed1 > 0, elapsed1)
        check("submit locked while running", ai_page.is_disabled("#panel-comments [data-submit]"))
        check("actions locked while running", ai_page.is_disabled("#panel-comments [data-act='regen']"))
        ai_page.wait_for_timeout(1500)
        elapsed2 = float(ai_page.inner_text("#panel-comments .gp-elapsed").replace("초", ""))
        w2 = float(ai_page.eval_on_selector("#panel-comments .gp-track i", "e => parseFloat(e.style.width)"))
        check("elapsed increases", elapsed2 > elapsed1 + 1, (elapsed1, elapsed2))
        check("progress width increases", w2 > w1, (w1, w2))
        check("status line shows stage", "생성 중" in ai_page.inner_text("#panel-comments .result-bar .status"))
        ai_page.evaluate("document.querySelector('#panel-comments [data-submit]').closest('form').requestSubmit()")
        ai_page.wait_for_timeout(250)
        toast_txt = ai_page.locator("#toastWrap").inner_text()
        check("duplicate run blocked", "이미 생성 중" in toast_txt, toast_txt)
        ai_page.wait_for_selector("#out-comments article.md", timeout=20000)
        ai_page.wait_for_timeout(300)
        out = ai_page.inner_text("#out-comments")
        check("AI result rendered", "서버 AI 응답" in out)
        check("footer shows 소요 time", "소요" in out)
        check("next steps rendered (3)", ai_page.locator("#panel-comments .next-steps button").count() == 3)
        check("no progress left after done", ai_page.locator("#panel-comments .gen-progress").count() == 0)

        print("\n[2b] 늦어질 때 '기다리지 않고 내장 엔진' 전환")
        slow2 = ctx.new_page()
        slow2_errors = []
        slow2.on("console", lambda m: slow2_errors.append(m.text) if m.type == "error" else None)
        slow2.on("pageerror", lambda e: slow2_errors.append(str(e)))

        def very_slow(route):
            if route.request.method == "GET":
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"ok": True, "hasKey": True}))
            slow2.wait_for_timeout(40000)
            return route.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "text": SERVER_TEXT}))

        slow2.route("**/api/generate*", very_slow)
        slow2.goto(base + "?server=1", wait_until="load")
        slow2.wait_for_timeout(400)
        slow2.click(".nav-item[data-nav='comments']")
        slow2.wait_for_timeout(200)
        slow2.click("#panel-comments [data-sample]")
        slow2.click("#panel-comments [data-submit]")
        slow2.wait_for_timeout(2000)
        check("fast button hidden early", not slow2.is_visible("#panel-comments .gp-fast"))
        slow2.wait_for_timeout(14500)
        check("fast button appears after 15s", slow2.is_visible("#panel-comments .gp-fast"))
        slow2.click("#panel-comments .gp-fast")
        slow2.wait_for_selector("#out-comments article.md", timeout=15000)
        fast_out = slow2.inner_text("#out-comments")
        check("fast path renders internal engine result", "빈틈 주제" in fast_out)
        check("fast path explains why", "내장 엔진으로 만들었습니다" in fast_out, fast_out[-200:])
        check("fast path console clean", not [m for m in slow2_errors if "Failed to load resource" not in m], slow2_errors[:3])

        print("\n[3] 결과에서 다음 도구로 이어쓰기")
        ai_page.click("#panel-comments .next-steps button[data-next='screening']")
        ai_page.wait_for_timeout(500)
        check("handoff moves to screening",
              ai_page.evaluate("document.body.getAttribute('data-view')") == "screening")
        check("handoff fills screening title",
              ai_page.input_value("#s-title") == "아이폰 17 한 달 실사용 후기", ai_page.input_value("#s-title"))
        ai_page.click(".nav-item[data-nav='comments']")
        ai_page.wait_for_timeout(250)
        ai_page.click("#panel-comments .next-steps button[data-next='series']")
        ai_page.wait_for_timeout(500)
        check("handoff fills series topic",
              ai_page.input_value("#se-topic") == "아이폰 17 한 달 실사용 후기", ai_page.input_value("#se-topic"))

        print("\n[4] 내장 엔진 경로 · 짧은 예상 시간")
        local = ctx.new_page()
        local_errors = []
        local.on("console", lambda m: local_errors.append(m.text) if m.type == "error" else None)
        local.on("pageerror", lambda e: local_errors.append(str(e)))
        local.goto(base, wait_until="load")
        local.wait_for_timeout(500)
        local.click(".nav-item[data-nav='comments']")
        local.wait_for_timeout(200)
        local.click("#panel-comments [data-sample]")
        local.click("#panel-comments [data-submit]")
        local.wait_for_timeout(250)
        eta_local = local.inner_text("#panel-comments .gp-eta")
        check("local ETA 1~2초", "1~2초" in eta_local, eta_local)
        local.wait_for_selector("#out-comments article.md", timeout=15000)
        check("local result rendered", "빈틈 주제" in local.inner_text("#out-comments"))
        check("local path console clean", not local_errors, local_errors[:3])

        print("\n[5] 복사 버튼 피드백")
        local.click("#panel-comments [data-act='copy']")
        local.wait_for_timeout(400)
        copy_label = local.locator("#panel-comments [data-act='copy']").inner_text()
        check("copy button confirms", "복사됨" in copy_label, copy_label)

        print("\n[6] AI 오류 → 내장 엔진 대체 안내")
        errp = ctx.new_page()
        err_errors = []
        errp.on("console", lambda m: err_errors.append(m.text) if m.type == "error" else None)
        errp.on("pageerror", lambda e: err_errors.append(str(e)))

        def failing(route):
            if route.request.method == "GET":
                return route.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"ok": True, "hasKey": True}))
            return route.fulfill(status=500, content_type="application/json",
                                 body=json.dumps({"ok": False, "error": "모의 Gemini 오류"}))

        errp.route("**/api/generate*", failing)
        errp.goto(base + "?server=1", wait_until="load")
        errp.wait_for_timeout(500)
        errp.click(".nav-item[data-nav='comments']")
        errp.wait_for_timeout(200)
        errp.click("#panel-comments [data-sample]")
        errp.click("#panel-comments [data-submit]")
        errp.wait_for_selector("#out-comments article.md", timeout=20000)
        err_out = errp.inner_text("#out-comments")
        check("fallback callout shown", "내장 엔진으로 만들었습니다" in err_out, err_out[:120])
        check("fallback reason included", "모의 Gemini 오류" in err_out)
        app_err = [m for m in err_errors if "Failed to load resource" not in m]
        check("fallback page has no app error", not app_err, app_err[:3])

        print("\n[7] 콘솔 · 요청 상태")
        check("main console errors 0", len(console_errors) == 0, console_errors[:5])
        check("main page exceptions 0", len(page_errors) == 0, page_errors[:5])
        check("ai page errors 0", len(ai_errors) == 0, ai_errors[:5])
        real_bad = [(s, u) for s, u in bad_responses if not (s == 404 and "/api/" in u)]
        check("no 4xx/5xx on main page", len(real_bad) == 0, real_bad[:5])

        print("\n[8] 레이아웃 가로 스크롤")
        for w in (1440, 1280, 1024, 768, 390, 360):
            local.set_viewport_size({"width": w, "height": 900})
            local.wait_for_timeout(150)
            ov = local.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
            check("no horizontal scroll @%d" % w, ov == 0, ov)

        print("\n[9] 캐시 버전")
        sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
        check("sw cache version 3.x", bool(_re.search(r"zziritpd-4\.\d+\.\d+", sw)), sw[:120])

        print("\n[10] 스크린샷")
        local.set_viewport_size({"width": 1440, "height": 1000})
        local.click(".nav-item[data-nav='comments']")
        local.wait_for_timeout(200)
        local.evaluate("window.scrollTo(0,0)")
        local.wait_for_timeout(300)
        try:
            os.makedirs(os.path.dirname(SHOT), exist_ok=True)
        except PermissionError:
            SHOT = os.path.join(ROOT, "screenshots", os.path.basename(SHOT))
            os.makedirs(os.path.dirname(SHOT), exist_ok=True)
        local.screenshot(path=SHOT)
        check("screenshot saved", os.path.exists(SHOT) and os.path.getsize(SHOT) > 40000, SHOT)

        browser.close()

    httpd.shutdown()
    print("\n" + "=" * 60)
    print("PASS %d / %d" % (len(passed), len(passed) + len(failed)))
    if failed:
        print("FAILED:")
        for n, d in failed:
            print(" -", n, "→", d)
        sys.exit(1)


if __name__ == "__main__":
    main()
