#!/usr/bin/env python3
"""
찌릿PD v4 · 1단계 완성도 + 채널 프로필 + 서버 연동 검증
실행:  LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v4.py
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
PORT = 18942
SHOT = os.environ.get("ZZIRIT_SHOT_DIR") and os.path.join(os.environ["ZZIRIT_SHOT_DIR"], "youtube-pd-stage1-v4.png") or os.path.abspath(os.path.join(os.path.dirname(ROOT), "..", "downloads", "youtube-pd-stage1-v4.png"))

passed = []
failed = []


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
    handler = functools.partial(QuietHandler, directory=ROOT)
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    httpd.allow_reuse_address = True
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


def main():
    global SHOT
    httpd = start_server()
    base = "http://127.0.0.1:%d/index.html" % PORT
    console_errors = []
    page_errors = []
    bad_responses = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: bad_responses.append((r.status, r.url)) if r.status >= 400 else None)

        page.goto(base, wait_until="load")
        page.wait_for_timeout(800)

        print("\n[1] 기본 UI · LIVE/LAB 구분")
        check("title", "찌릿PD" in page.title(), page.title())
        check("LIVE section labels", page.locator(".nav-sec.live-sec").count() == 2)
        # v3.0: 06·07·09가 실제 AI/실데이터로 승격 → LAB 섹션 없음, 전 도구 LIVE
        check("LIVE section covers 01–10", page.locator(".nav-sec.live-sec").count() == 2)
        check("LAB section removed", page.locator(".nav-sec.lab-sec").count() == 0,
              page.locator(".nav-sec.lab-sec").count())
        live_nav = page.eval_on_selector_all(".rail .nav-item", "els=>els.map(e=>e.dataset.nav)")
        live_tools = [k for k in live_nav if k in ("comments", "format", "screening", "series", "collab", "thumbnail", "ocean", "autopsy", "quest", "shorts")]
        check("rail order 01–10", live_tools == ["comments", "format", "screening", "series", "collab",
                                                 "thumbnail", "ocean", "autopsy", "quest", "shorts"], live_nav)
        check("stage-1 profile chips", page.locator(".badge.profile-chip[data-profile-open]").count() >= 5)
        live_badges = page.locator(".head-badges .badge.live-badge").count()
        check("LIVE badges in stage-1 panels", live_badges >= 5, live_badges)
        # v3.0: 모든 도구가 LIVE — LAB 배지는 0개
        check("LAB badges removed", page.locator(".head-badges .badge.sim").count() == 0,
              page.locator(".head-badges .badge.sim").count())
        # 01–05 + 방송 구성(S) + 06~10 = 11
        check("LIVE badges 11 (01–05·S·06–10)", page.locator(".head-badges .badge.live-badge").count() == 11,
              page.locator(".head-badges .badge.live-badge").count())

        print("\n[2] 채널 프로필 저장")
        page.click("#profileBtn")
        check("profile modal opens", page.locator("#profileModal").is_visible())
        page.click("#pfSample")
        preview = page.locator("#pfPreview").inner_text()
        check("preview reflects face/budget", "얼굴 비공개" in preview and "3만 원" in preview, preview[:120])
        page.click("#pfSave")
        page.wait_for_timeout(300)
        stored = page.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')).profile")
        check("profile stored in localStorage", stored.get("face") == "off" and str(stored.get("budget")) == "3", stored)
        check("home strip active", "반영 중" in page.locator("#profileTag").inner_text())
        check("home summary", "얼굴 비공개" in page.locator("#profileSummary, #profileSum").last.inner_text())
        chip_txt = page.locator(".badge.profile-chip").first.inner_text()
        check("profile chip summary", "얼굴 비공개" in chip_txt and "3만 원" in chip_txt, chip_txt)

        print("\n[3] 1단계 5개 도구 · 프로필 자동 반영 + 실전 블록")
        required = ["A-roll", "B-roll", "시청자 이탈 방어 장치", "내 채널 프로필 적용", "얼굴 비공개", "3만 원"]

        # 02 format: field 자동 채움
        page.click(".nav-item[data-nav='format']")
        page.wait_for_timeout(200)
        check("02 field autofill", page.input_value("#f-field") == "자취 요리", page.input_value("#f-field"))
        check("02 tone autofill", page.input_value("#f-tone") == "친근", page.input_value("#f-tone"))

        # 05 collab
        page.click(".nav-item[data-nav='collab']")
        page.wait_for_timeout(200)
        check("05 field autofill", page.input_value("#co-field") == "자취 요리")
        check("05 channel autofill", page.input_value("#co-name") == "자취밥상")
        check("05 size autofill", page.input_value("#co-size") == "micro")

        # 04 series
        page.click(".nav-item[data-nav='series']")
        page.wait_for_timeout(200)
        check("04 budget autofill = 3", page.input_value("#se-budget") == "3", page.input_value("#se-budget"))

        tools = [
            ("comments", "댓글창 갈증 레이더", "촬영 첫 15초", True),
            ("format", "떡상 포맷 이식기", "촬영 첫 15초", True),
            ("screening", "가상 시청자 시사회", "오프닝 15초 교체안", True),
            ("series", "세계관 설계자", "1화 오프닝 15초", False),
            ("collab", "합방 매칭", "합방 영상 오프닝 15초", True),
        ]
        for tool, name, opening, use_sample in tools:
            page.click(".nav-item[data-nav='%s']" % tool)
            page.wait_for_timeout(250)
            if use_sample:
                page.click("#panel-%s [data-sample]" % tool)
                page.wait_for_timeout(120)
            elif tool == "series":
                page.fill("#se-topic", "월 30만 원 자취 요리")
            page.click("#panel-%s [data-submit]" % tool)
            page.wait_for_selector("#out-%s article.md" % tool, timeout=20000)
            page.wait_for_timeout(250)
            md = page.inner_text("#out-%s" % tool)
            check("%s generates report" % tool, len(md) > 1800, len(md))
            check("%s opener section" % tool, opening in md, md[:80])
            for req in required:
                check("%s has %s" % (tool, req), req in md)
            quotes = md.count('"')
            check("%s opener has 4 verbatim lines" % tool, quotes >= 8, quotes)
            check("%s metrics render" % tool, page.locator("#panel-%s .metrics .metric" % tool).count() >= 4)
            if tool == "series":
                check("series uses profile budget 3", "3만 원" in md and "예산은 3만 원" in md)
            if tool == "screening":
                check("screening replaced intro advice", "인트로" in md)

        print("\n[4] 미설정 프로필은 중립 문구")
        page.click("#profileBtn")
        page.click("#pfClear")
        page.click("#pfSave")
        page.wait_for_timeout(250)
        page.click(".nav-item[data-nav='comments']")
        page.wait_for_timeout(200)
        page.click("#panel-comments [data-submit]")
        page.wait_for_selector("#out-comments article.md", timeout=20000)
        page.wait_for_timeout(200)
        md = page.inner_text("#out-comments")
        check("no-profile neutral block", "아직 프로필이 없습니다" in md, md[:100])
        check("no-profile avoids face assumption", "얼굴 비공개" not in md)

        # 프로필 복원
        page.click("#profileBtn")
        page.click("#pfSample")
        page.click("#pfSave")
        page.wait_for_timeout(250)

        print("\n[5] LAB(2단계) 회귀")
        page.click(".nav-item[data-nav='shorts']")
        page.wait_for_timeout(200)
        page.click("#panel-shorts [data-sample]")
        page.click("#panel-shorts [data-submit]")
        page.wait_for_selector("#out-shorts article.md", timeout=20000)
        check("shorts still works", len(page.inner_text("#out-shorts")) > 1000)

        print("\n[6] 유튜브 자동 수집 · 로컬 폴백")
        page.click(".nav-item[data-nav='comments']")
        page.wait_for_timeout(200)
        page.fill("#c-topic", "https://youtu.be/dQw4w9WgXcQ")
        page.click("#ytFetchBtn")
        page.wait_for_timeout(400)
        msg = page.locator("#ytStatus").inner_text()
        check("local youtube fallback message", "로컬" in msg or "미배포" in msg, msg)

        print("\n[7] 새로고침 후 프로필 유지")
        page.reload(wait_until="load")
        page.wait_for_timeout(900)
        check("profile persists after reload", "얼굴 비공개" in page.locator("#profileSum").inner_text())

        print("\n[8] 스크린샷 저장")
        page.click(".nav-item[data-nav='comments']")
        page.wait_for_timeout(250)
        page.click("#panel-comments [data-submit]")
        page.wait_for_selector("#out-comments article.md", timeout=20000)
        page.wait_for_timeout(400)
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(300)
        try:
            os.makedirs(os.path.dirname(SHOT), exist_ok=True)
        except PermissionError:
            SHOT = os.path.join(ROOT, "screenshots", os.path.basename(SHOT))
            os.makedirs(os.path.dirname(SHOT), exist_ok=True)
        page.screenshot(path=SHOT, full_page=False)
        check("screenshot saved", os.path.exists(SHOT) and os.path.getsize(SHOT) > 50000, SHOT)

        print("\n[9] 서버 프록시 경로 (모의 응답)")
        server_text = "# 서버 AI 응답\n\n" + ("서버에서 만든 기획안입니다. " * 8)
        page2 = ctx.new_page()
        p2_errors = []
        page2.on("console", lambda m: p2_errors.append(m.text) if m.type == "error" else None)
        page2.on("pageerror", lambda e: p2_errors.append(str(e)))

        def route_generate(route):
            if route.request.method == "GET":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "models": ["gemini-2.5-flash"]}))
            else:
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "text": server_text, "model": "gemini-2.5-flash"}))

        page2.route("**/api/generate*", route_generate)
        page2.goto(base + "?server=1", wait_until="load")
        page2.wait_for_timeout(600)
        check("server AI detected", "서버 AI" in page2.locator("#engineChipTxt").inner_text(),
              page2.locator("#engineChipTxt").inner_text())
        page2.click(".nav-item[data-nav='comments']")
        page2.click("#panel-comments [data-sample]")
        page2.click("#panel-comments [data-submit]")
        page2.wait_for_selector("#out-comments article.md", timeout=20000)
        out2 = page2.inner_text("#out-comments")
        check("server result rendered", "서버에서 만든 기획안" in out2)
        check("footer says 서버 AI", "서버 AI" in out2)
        check("server path console clean", not p2_errors, p2_errors[:3])

        print("\n[10] 유튜브 수집 경로 (모의 응답)")
        page3 = ctx.new_page()
        page3.route("**/api/youtube*", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps({"ok": True,
                             "video": {"id": "dQw4w9WgXcQ", "title": "테스트 영상 제목", "channelTitle": "테스트 채널",
                                       "viewCount": 123456, "commentCount": 3},
                             "comments": ["댓글 하나", "댓글 둘", "댓글 셋"]})))
        page3.goto(base + "?server=1", wait_until="load")
        page3.wait_for_timeout(400)
        page3.click(".nav-item[data-nav='comments']")
        page3.fill("#c-topic", "https://youtu.be/dQw4w9WgXcQ")
        page3.click("#ytFetchBtn")
        page3.wait_for_timeout(500)
        check("youtube title filled", page3.input_value("#c-topic") == "테스트 영상 제목", page3.input_value("#c-topic"))
        check("youtube comments filled", page3.input_value("#c-comments") == "댓글 하나\n댓글 둘\n댓글 셋")
        check("youtube status ok", "3개" in page3.locator("#ytStatus").inner_text(), page3.locator("#ytStatus").inner_text())

        print("\n[11] 콘솔/요청 상태")
        allowed_404 = [u for s, u in bad_responses if s == 404 and ("/api/" in u)]
        real_bad = [(s, u) for s, u in bad_responses if not (s == 404 and "/api/" in u)]
        check("console errors 0", len(console_errors) == 0, console_errors[:5])
        check("page exceptions 0", len(page_errors) == 0, page_errors[:5])
        check("4xx/5xx 0 (except local api probes)", len(real_bad) == 0, real_bad[:5])
        if allowed_404:
            print("  NOTE  local API probes (skipped by design):", allowed_404)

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
