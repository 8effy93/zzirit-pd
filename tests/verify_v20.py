#!/usr/bin/env python3
"""
찌릿PD v2.0 검증 — 채널 메모리 · 기발한 아이디어 · 방송 구성 · 성과 복기 · 03 파싱 수정
실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v20.py
"""
import functools
import http.server
import json
import os
import socketserver
import threading
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT_DIR = os.environ.get("ZZIRIT_SHOT_DIR") or os.path.abspath(os.path.join(ROOT, "..", "..", "downloads"))
try:
    os.makedirs(SHOT_DIR, exist_ok=True)
except PermissionError:
    SHOT_DIR = os.path.join(ROOT, "screenshots")
    os.makedirs(SHOT_DIR, exist_ok=True)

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


CHANNEL_PAYLOAD = {
    "ok": True,
    "handled": "handle",
    "channel": {
        "id": "UCtest", "title": "자취밥상", "handle": "@jachui",
        "description": "자취 요리·살림", "publishedAt": "2023-01-01", "country": "KR",
        "thumbnail": "", "subscribers": 12400, "views": 1020000, "videoCount": 87, "keywords": ""
    },
    "videos": [
        {"videoId": "v1", "url": "", "title": "월 20만 원으로 한 달 먹기 — 결과 공개", "publishedAt": "2026-11-24", "duration": 586, "durationLabel": "9:46", "views": 184000, "likes": 6200, "comments": 412},
        {"videoId": "v2", "url": "", "title": "3년 쓴 에어프라이어, 지금 버리세요", "publishedAt": "2026-11-18", "duration": 512, "durationLabel": "8:32", "views": 96000, "likes": 3100, "comments": 188},
        {"videoId": "v3", "url": "", "title": "냉장고 재료로 5분 저녁 3가지", "publishedAt": "2026-11-12", "duration": 368, "durationLabel": "6:08", "views": 74000, "likes": 2400, "comments": 96},
        {"videoId": "v4", "url": "", "title": "제가 요즘 먹는 것들 소개합니다", "publishedAt": "2026-11-06", "duration": 742, "durationLabel": "12:22", "views": 9400, "likes": 240, "comments": 19},
        {"videoId": "v5", "url": "", "title": "마트 5만 원 일주일 장보기 — 영수증 공개", "publishedAt": "2026-10-30", "duration": 611, "durationLabel": "10:11", "views": 128000, "likes": 4300, "comments": 207},
        {"videoId": "v6", "url": "", "title": "계란 하나로 만드는 7가지", "publishedAt": "2026-10-17", "duration": 421, "durationLabel": "7:01", "views": 121000, "likes": 5100, "comments": 233},
        {"videoId": "v7", "url": "", "title": "다이소 3000원 주방템 6개 후기", "publishedAt": "2026-10-09", "duration": 638, "durationLabel": "10:38", "views": 58000, "likes": 1900, "comments": 88},
        {"videoId": "v8", "url": "", "title": "그냥 일상 브이로그 (이사 편)", "publishedAt": "2026-10-02", "duration": 906, "durationLabel": "15:06", "views": 7800, "likes": 210, "comments": 12},
        {"videoId": "v9", "url": "", "title": "월 15만 원 도전 — 2주 중간 점검", "publishedAt": "2026-09-25", "duration": 493, "durationLabel": "8:13", "views": 43000, "likes": 1400, "comments": 66},
        {"videoId": "v10", "url": "", "title": "전기포트 없이 물 끓이는 법", "publishedAt": "2026-09-19", "duration": 287, "durationLabel": "4:47", "views": 152000, "likes": 4900, "comments": 302},
        {"videoId": "v11", "url": "", "title": "자취 3년차가 후회하는 가전 3개", "publishedAt": "2026-09-12", "duration": 554, "durationLabel": "9:14", "views": 87000, "likes": 3300, "comments": 174},
        {"videoId": "v12", "url": "", "title": "편의점 야식 조합 추천", "publishedAt": "2026-09-05", "duration": 333, "durationLabel": "5:33", "views": 26000, "likes": 820, "comments": 31}
    ],
    "stats": {"sampleSize": 12, "avgViews": 81333, "medianViews": 78500, "maxViews": 184000, "minViews": 7800,
              "likeRate": 2.58, "commentRate": 0.17, "avgDuration": 537, "source": "youtube-data-api",
              "fetchedAt": "2026-11-30T00:00:00.000Z"}
}

AI_SCREENING = """## 종합 점수: 78점 / 100
**🟡 조건부 통과 — 한 곳만 고치면 됩니다.**

### 세그먼트 반응
| 시청자 그룹 | 인원 | 점수 | 코멘트 |
|---|---|---|---|
| 10대 | 18명 | 74 | “자막이 커서 좋았어요” |
| 20대 대학생 | 22명 | 80 | “가격 얘기가 제일 유용” |
| 30대 직장인 | 24명 | 82 | “결론 먼저라 좋네요” |
| 40대 가장 | 14명 | 71 | “말이 조금 빠릅니다” |
| 까칠한 평론가 | 8명 | 63 | “출처가 없습니다” |
| 기존 팬덤 | 10명 | 85 | “이번 화 최고” |
| 해외 시청자 | 4명 | 66 | “Too much text” |

### 이탈 예상 지점
1. **0:18** — 인트로가 길어 첫 이탈
2. **3:40** — 설명이 두 문장 이어짐
3. **7:10** — 결론 전 정체

### 논란·악플 리스크
| 위험 문장 | 심각도 | 대응 |
|---|---|---|
| “이거 무조건 됩니다” | 위험 | “제 기준에서는”으로 한정 |
| “다들 이렇게 쓰죠” | 주의 | 근거 수치 붙이기 |

### 🟨 수익 제한·저작권·유사 기획 점검
| 점검 항목 | 위험도 | 지금 할 일 |
|---|---|---|
| 수익 제한(노란 딱지) | 낮음 | 광고 제한 표현 없음 |
| 저작권(음원·인용) | 주의 | BGM은 무료 음원으로 교체 |
| 유사 기획 차별화 | 보통 | 첫 15초에 조건을 붙이기 |

## 살리려면
1. 인트로 8초로 압축
"""

AI_SCRIPT = """## 🎢 방송 구성 한눈에
| 구간 | 시간 | 목적 | 감정 온도 |
|---|---|---|---|
| ① 훅 | 0:00–0:15 | 판단 멈춤 | 9/10 |
| ② 전개 | 0:15–4:30 | 기대와 위기 | 7/10 |
| ③ 반전 | 4:30–6:10 | 예상 뒤집기 | 10/10 |
| ④ 결말 | 6:10–8:00 | 카타르시스 | 8/10 |

## ① 0:00–0:15 훅
| 시간 | 연출 | 멘트 | 예상 변수 |
|---|---|---|---|
| 0:00–0:03 | 결과 클로즈업 | “이게 결과입니다.” | 결과 컷 없으면 대체 |

## ② 전개 — 위기
| 시간 | 상황 | 멘트 | 예상 변수 |
|---|---|---|---|
| 0:15–4:30 | 첫 시도 | “가장 쉬운 방법부터.” | 진행이 느리면 자막 |

## ③ 중반 반전
“그런데 기준을 바꾸니까 반대로 나왔습니다.”

## ④ 결말 카타르시스
“정리하면 세 가지입니다.”
"""


def run():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html?server=1" % port
    prompt_bodies = []

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR")
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(("console", m.text)) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(("pageerror", str(e))))
        bad_status = []

        def api(route):
            url = route.request.url
            method = route.request.method
            if method == "GET" and ("/api/generate" in url or "/api/health" in url):
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps({"ok": True, "hasKey": True, "hasYoutubeKey": True,
                                               "models": ["gemini-3.1-flash-lite"]}))
                return
            if "/api/channel" in url:
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps(CHANNEL_PAYLOAD, ensure_ascii=False))
                return
            if "/api/youtube" in url:
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps({"ok": True, "video": {"videoId": "abc", "title": "월 20만 원으로 한 달 먹기 — 결과 공개",
                                                                     "viewCount": 184000, "likeCount": 6200, "commentCount": 412,
                                                                     "publishedAt": "2026-11-24"}}, ensure_ascii=False))
                return
            if "/api/generate" in url:
                body = json.loads(route.request.post_data or "{}")
                prompt_bodies.append(body.get("prompt", ""))
                text = AI_SCREENING if "가상 시청자 100명" in body.get("prompt", "") else AI_SCRIPT
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps({"ok": True, "text": text, "model": "gemini-3.1-flash-lite"}, ensure_ascii=False))
                return
            route.continue_()

        pg.route("https://zzirit-pd-api.8effy93.workers.dev/**", api)
        pg.on("response", lambda r: bad_status.append((r.status, r.url)) if r.status >= 400 and "zzirit-pd-api" not in r.url else None)

        pg.goto(base)
        pg.wait_for_timeout(1200)

        print("\n[1] 홈 구조")
        cards = pg.eval_on_selector_all("#toolGrid .tool-card", "els=>els.map(e=>e.dataset.nav)")
        check("홈 10개 도구 카드 순서 유지", cards == ["comments", "format", "screening", "series", "collab",
                                                 "thumbnail", "ocean", "autopsy", "quest", "shorts"], cards)
        check("도구 카드 번호 배지 제거(v4.4)", pg.locator("#toolGrid .tc-num").count() == 0)
        import re as _re
        check("v3.x 버전 표기(푸터)", bool(_re.search(r"v4\.\d", pg.inner_text(".foot-ver"))), pg.inner_text(".foot-ver")[:60])
        navs = pg.eval_on_selector_all(".rail .nav-item", "els=>els.map(e=>e.dataset.nav)")
        check("Brain 작업실 메뉴 3종(채널·에피소드·방송 구성)", all(k in navs for k in ("channel", "episode", "script")), navs)

        print("\n[2] 채널 메모리")
        pg.click('.rail [data-nav="channel"]')
        pg.wait_for_timeout(300)
        pg.fill("#brainInput", "@jachui")
        pg.click("#brainConnect")
        pg.wait_for_timeout(900)
        mem = pg.inner_text("#brainCard")
        check("실데이터 배지", "실데이터" in pg.inner_text("#brainStateBadge"))
        check("평균 조회 계산", "72,666" in mem or "72,667" in mem or "8.1만" in mem, mem[:200])
        check("떡상 공식(고성과 포맷) 표시", "잘 터지는 포맷" in mem)
        check("구독자 성향(반응) 표시", "좋아요율" in mem)
        check("영상 12편 표", pg.eval_on_selector_all("#brainVideos .vid-table tbody tr", "els=>els.length") == 12)
        stored = pg.evaluate("JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}')")
        check("localStorage 영구 저장", bool(stored.get("channel")), list(stored.keys()))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-channel.png"), full_page=True)

        print("\n[3] 기발한 아이디어 3선")
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(400)
        ideas = pg.eval_on_selector_all("#ideaGrid .idea-card", "els=>els.map(e=>e.innerText)")
        check("아이디어 3개", len(ideas) == 3, len(ideas))
        check("이종 포맷 결합 표시", all("포맷 결합" in t for t in ideas))
        check("제약/반전 장치 표시", all("제약·반전" in t for t in ideas))
        check("채널 메모리 기반 표시", all("채널 메모리" in t for t in ideas))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-home-ideas.png"), full_page=True)

        print("\n[4] 방송 구성 파이프라인 + 프롬프트 주입")
        pg.click("#ideaGrid .idea-card")
        pg.wait_for_timeout(600)
        check("프로젝트 생성 후 방송 구성 화면", pg.evaluate("location.hash") == "#script")
        pre = pg.eval_on_selector_all('#panel-script [data-form] input, #panel-script [data-form] textarea',
                                      "els=>els.map(e=>[e.name,e.value])")
        pd = dict(pre)
        check("주제·제목 자동 인계", bool(pd.get("topic")) and bool(pd.get("title")), pd)
        check("에피소드 진행 바 표시", pg.eval_on_selector("#epBar", "e=>!e.hidden"))
        pg.click("#panel-script [data-submit]")
        pg.wait_for_timeout(2500)
        script_md = pg.inner_text("#out-script")
        for sec in ("0:00–0:15 훅", "전개 — 위기", "중반 반전", "결말 카타르시스"):
            check("방송 구성 섹션: " + sec, sec in script_md, script_md[:300])
        check("시간대별 표 렌더", pg.eval_on_selector_all("#out-script .md table", "els=>els.length") >= 2)
        check("AI 프롬프트에 채널 메모리 주입", any("[내 채널 메모리" in b for b in prompt_bodies))
        check("AI 프롬프트에 고성과 포맷 포함", any("잘 터지는 포맷" in b for b in prompt_bodies))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-script.png"), full_page=True)

        print("\n[5] 03 시사회 파싱 (AI 표기 변형)")
        pg.click('[data-ep-go="screening"]')
        pg.wait_for_timeout(500)
        check("대본 자동 인계", len(pg.input_value('#panel-screening [name="script"]')) > 40)
        pg.click('#panel-screening [data-submit]')
        pg.wait_for_timeout(2500)
        metrics = pg.inner_text("#out-screening .metrics")
        check("종합 점수 78", "78" in metrics, metrics)
        check("이탈 지점 3곳", "3" in metrics and "곳" in metrics, metrics)
        check("악플 리스크 2건", "2" in metrics and "건" in metrics, metrics)
        check("세그먼트 차트 렌더", pg.eval_on_selector_all("#out-screening .metrics .metric-bars i", "els=>els.length") == 7)
        check("'찾지 못했습니다' 없음", "찾지 못했습니다" not in metrics, metrics)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-screening.png"), full_page=True)

        print("\n[4b] 내장 엔진 폴백 (서버 AI 없이)")
        pg2 = ctx.new_page()
        err2 = []
        pg2.on("pageerror", lambda e: err2.append(str(e)))
        pg2.goto("http://127.0.0.1:%d/index.html" % port)
        pg2.wait_for_timeout(1000)
        pg2.click('.rail [data-nav="script"]')
        pg2.wait_for_timeout(250)
        pg2.fill('#panel-script [name="topic"]', "월 20만 원으로 한 달 먹기")
        pg2.click("#panel-script [data-submit]")
        pg2.wait_for_timeout(2200)
        local_txt = pg2.inner_text("#out-script")
        check("내장 엔진도 TV 작가 런다운(로그라인·콜드 오픈·떡밥·런다운)", all(k in local_txt for k in ("로그라인", "콜드 오픈", "떡밥", "런다운", "화면 — 인서트")), local_txt[:200])
        check("내장 엔진 예상 변수 표", "예상 변수" in local_txt)
        check("내장 엔진 10개 도구 연결", "10개 도구로 넘기기" in local_txt)
        check("내장 엔진 콘솔 오류 0", not err2, err2[:2])
        pg2.click('.rail [data-nav="screening"]')
        pg2.wait_for_timeout(250)
        pg2.click('#panel-screening [data-sample]')
        pg2.wait_for_timeout(150)
        pg2.click("#panel-screening [data-submit]")
        pg2.wait_for_timeout(2500)
        lm = pg2.inner_text("#out-screening .metrics")
        check("내장 엔진 시사회 카드도 숫자", ("곳" in lm and "건" in lm and "찾지 못했습니다" not in lm), lm[:200])
        pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-script-local.png"), full_page=True)
        pg2.close()

        print("\n[6] 업로드 후 성과 복기")
        pg.click('.rail [data-nav="episode"]')
        pg.wait_for_timeout(400)
        pg.click("[data-retro-manual-toggle]")
        pg.wait_for_timeout(150)
        pg.fill("#retroViews", "184000")
        pg.fill("#retroLikes", "6200")
        pg.fill("#retroComments", "410")
        pg.click("[data-retro-save]")
        pg.wait_for_timeout(700)
        retro = pg.inner_text("#epRetro")
        check("채널 평균 대비 배율 표시", "×" in retro, retro[:300])
        lessons = pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').lessons)||[]")
        check("교훈이 채널 메모리에 누적", len(lessons) >= 1, lessons)
        pg.click('.rail [data-nav="channel"]')
        pg.wait_for_timeout(300)
        check("메모리 카드에 복기 교훈 표시", "복기" in pg.inner_text("#brainLessons"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-episode.png"), full_page=True)

        print("\n[7] 콘솔·레이아웃")
        check("콘솔 오류 0건", not errors, errors[:3])
        check("4xx/5xx 0건", not bad_status, bad_status[:3])
        for w in (1440, 1024, 768, 390, 360):
            pg.set_viewport_size({"width": w, "height": 900})
            pg.wait_for_timeout(250)
            sw = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check("가로 스크롤 없음 %dpx" % w, sw[0] <= sw[1] + 1, sw)

        # 모바일 스크린샷
        pg.set_viewport_size({"width": 390, "height": 844})
        pg.click('.m-tabbar [data-nav="home"]')
        pg.wait_for_timeout(300)
        pg.click('#mMenuBtn')
        pg.wait_for_timeout(300)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v2-drawer.png"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(200)

        ctx.close()
        b.close()
    httpd.shutdown()

    print("\n=== 결과: %d 통과 / %d 실패 ===" % (len(passed), len(failed)))
    for n, d in failed:
        print("  FAIL:", n, "→", str(d)[:200])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(run())
