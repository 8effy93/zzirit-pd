#!/usr/bin/env python3
"""
찌릿PD v2.2 검증 — 01 갈증 레이더 반복 키워드 집계 통일
 (상단 카드 · 진단 요약 · AI 프롬프트가 같은 단어·같은 횟수를 쓰는지)
실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v22.py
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


AI_MD = """## 📡 진단 요약

| 항목 | 값 |
|---|---|
| 분석한 댓글 | **20개** · 공백 제외 329자 |
| 반복 키워드 | 배터리(12회), 비교(9회), 케이스(7회) |
| 질문·요청 댓글 | 14개 (70%) |
| 감정 온도 | 🔥 뜨거움 — 질문이 절반 가까이 |

**한 줄 결론** — 시청자는 이미 다음 영상을 주문하고 있습니다.

## 🕳️ 아무도 안 찍은 빈틈 주제 3

### 1. 배터리 3개월 뒤 실제 상태

> "저도 이번에 바꿨는데 배터리가 진짜 오래가요"

- **왜 빈틈인가** — 대부분의 리뷰는 개봉 1주일입니다.
- **근거** — 댓글 2건이 이 지점을 직접 언급했습니다.

## 🎯 추천 제목 3개

| # | 제목 | 클릭을 만드는 심리 | 예상 반응 |
|---|---|---|---|
| 1 | 배터리 3개월 뒤 실제 상태 | 신뢰·시간 | 상 |
"""


def card_counts(txt):
    """상단 카드의 (단어, 횟수) 목록을 읽는다."""
    m = re.search(r"반복 키워드 상위\s*(\d+)\s*개(.*?)전체 댓글", txt, re.S)
    if not m:
        return None
    pairs = re.findall(r"([^\n]+)\n(\d+)회", m.group(2))
    return [(w.strip(), int(v)) for w, v in pairs]


def summary_counts(txt):
    """진단 요약 표의 반복 키워드 줄을 읽는다."""
    for line in txt.split("\n"):
        if "반복 키워드" in line:
            pairs = re.findall(r"`?([^`·\n\t|]+?)`?\s*(\d+)회", line)
            if pairs:
                return [(w.strip(" `"), int(v)) for w, v in pairs]
    return None


def open_comments(pg, sample=True, topic="", comments=""):
    pg.click("#panel-comments [data-sample]") if sample else None
    if not sample:
        pg.fill("#c-topic", topic)
        pg.fill("#c-comments", comments)
    pg.click("#panel-comments [data-submit]")
    pg.wait_for_selector("#out-comments article.md", timeout=20000)
    pg.wait_for_timeout(250)


def run():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html" % port
    prompts = []

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR")
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))

        pg.goto(base, wait_until="load")
        pg.wait_for_timeout(900)
        pg.click(".nav-item[data-nav='comments']")
        pg.wait_for_timeout(300)

        print("\n[1] 내장 엔진 — 샘플 댓글 20개")
        open_comments(pg)
        card_txt = pg.inner_text("#out-comments .metrics")
        md_txt = pg.inner_text("#out-comments article.md")
        check("카드에 '반복 키워드 상위 5개'", "반복 키워드 상위 5개" in card_txt, card_txt[:200])
        check("카드에 기준 문구", "전체 댓글 20개 원문 기준" in card_txt, card_txt[-160:])
        check("카드에 횟수 칩", "4회" in card_txt and "2회" in card_txt, card_txt)
        cc = card_counts(card_txt)
        sc = summary_counts(md_txt)
        check("카드에서 (단어,횟수) 5쌍 파싱", cc is not None and len(cc) == 5, cc)
        check("진단 요약에서 (단어,횟수) 파싱", sc is not None and len(sc) >= 3, sc)
        check("카드·진단 요약 숫자 완전 일치", cc == sc, "%s vs %s" % (cc, sc))
        check("배터리 4회로 일치", cc and sc and cc[0] == ("배터리", 4) and sc[0] == ("배터리", 4), (cc, sc))
        check("요약 줄에 '상위 5개 · 전체 댓글 기준'", "상위 5개 · 전체 댓글 기준" in md_txt, md_txt[:400])
        check("지표 카드 4개 렌더", pg.locator("#panel-comments .metrics .metric").count() >= 4,
              pg.locator("#panel-comments .metrics .metric").count())
        check("카드·요약에 서로 다른 횟수 없음", not re.search(r"\(\d+회\)", md_txt), md_txt[:300])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v22-comments.png"), full_page=False)

        print("\n[2] AI 경로 — 프롬프트 주입 · 요약 줄 보정")
        ctx2 = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR")
        pg2 = ctx2.new_page()
        ai_errors = []
        pg2.on("console", lambda m: ai_errors.append(m.text) if m.type == "error" else None)
        pg2.on("pageerror", lambda e: ai_errors.append(str(e)))

        def api(route):
            if route.request.method == "GET":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "models": ["gemini-3.1-flash-lite"]}))
            else:
                prompts.append(route.request.post_data or "")
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "text": AI_MD, "model": "gemini-3.1-flash-lite"}))

        pg2.route("**/api/generate*", api)
        pg2.goto(base + "?server=1", wait_until="load")
        pg2.wait_for_timeout(900)
        pg2.click(".nav-item[data-nav='comments']")
        pg2.wait_for_timeout(300)
        open_comments(pg2)
        gen_prompts = [x for x in prompts if "사전 집계" in x]
        prompt = json.loads(gen_prompts[-1] if gen_prompts else (prompts[-1] if prompts else "{}")).get("prompt", "")
        check("프롬프트에 사전 집계 블록", "## 반복 키워드 사전 집계" in prompt, prompt[:200])
        check("프롬프트에 배터리 4회", "- 배터리: 4회" in prompt, prompt[prompt.find("사전 집계"):][:260])
        check("프롬프트에 상위 5개 기준 안내", "상위 5개만 집계했다" in prompt)
        ai_card = pg2.inner_text("#out-comments .metrics")
        ai_md = pg2.inner_text("#out-comments article.md")
        ai_cc, ai_sc = card_counts(ai_card), summary_counts(ai_md)
        check("AI 카드·요약 숫자 일치", ai_cc == ai_sc and ai_cc is not None, "%s vs %s" % (ai_cc, ai_sc))
        check("AI가 쓴 12회·9회가 남지 않음", "12회" not in ai_md and "9회" not in ai_md)
        check("AI 요약도 배터리 4회", ai_sc and ai_sc[0] == ("배터리", 4), ai_sc)
        check("AI 경로 콘솔 오류 0", not ai_errors, ai_errors[:2])
        pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v22-ai.png"), full_page=False)

        print("\n[3] 경계값 — 댓글 없음 · 특수문자 · 한 줄")
        pg3 = ctx.new_page()
        e3 = []
        pg3.on("pageerror", lambda e: e3.append(str(e)))
        pg3.goto(base, wait_until="load")
        pg3.wait_for_timeout(800)
        pg3.click(".nav-item[data-nav='comments']")
        pg3.wait_for_timeout(250)
        open_comments(pg3, sample=False, topic="아이폰 17 후기", comments="")
        t = pg3.inner_text("#out-comments")
        check("댓글 없음: 카드 '상위 5개'", "반복 키워드 상위 5개" in t, t[:200])
        check("댓글 없음: 요약 '—'", "— (댓글을 붙이면 집계)" in t)
        check("댓글 없음: 크래시 없음", e3 == [], e3[:2])

        comic = "배터리 배터리 배터리 한 줄에 세 번\nC++ 컴파일러 와 GCC 비교\n*별표* 특수문자 [괄호] (정규식) \\\\ .* 테스트"
        open_comments(pg3, sample=False, topic="테스트 (C++) [정규식] \\\\.*", comments=comic)
        t = pg3.inner_text("#out-comments")
        check("특수문자: 배터리 3회 집계", "배터리\n3회" in t or "배터리 3회" in t, t[:300])
        check("특수문자: 카드·요약 일치", card_counts(pg3.inner_text("#out-comments .metrics")) ==
              summary_counts(pg3.inner_text("#out-comments article.md")))
        open_comments(pg3, sample=False, topic="주제", comments="한 줄짜리 짧은 댓글")
        t = pg3.inner_text("#out-comments")
        check("한 줄: 카드 상위 N개 = 요약 상위 N개",
              ("반복 키워드 상위 3개" in t) and ("상위 3개 · 전체 댓글 기준" in t), t[:400])
        check("경계값 콘솔 오류 0", e3 == [], e3[:2])

        print("\n[4] 모바일 레이아웃")
        for w in (390, 360):
            pg.set_viewport_size({"width": w, "height": 900})
            pg.wait_for_timeout(250)
            sw = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check("가로 스크롤 없음 %dpx" % w, sw[0] <= sw[1] + 1, sw)
        pg.set_viewport_size({"width": 390, "height": 844})
        pg.wait_for_timeout(250)
        open_comments(pg)
        check("모바일에서도 카드·요약 일치", card_counts(pg.inner_text("#out-comments .metrics")) ==
              summary_counts(pg.inner_text("#out-comments article.md")))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v22-mobile.png"), full_page=True)

        print("\n[5] 대외 문구 · 콘솔")
        leak = []
        for fn in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
            txt = open(os.path.join(ROOT, fn), encoding="utf-8").read().lower()
            if BAN_KO in txt or BAN_EN in txt:
                leak.append(fn)
        check("대외 파일에 금칙어 0건", not leak, leak)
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
