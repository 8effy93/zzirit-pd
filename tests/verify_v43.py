#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.3 검증 — 작업실 UI 다이어트 · CSS 깨짐 2건 · 기술 용어 정리 · 06 실제 유튜브 경쟁 썸네일

A. 작업실 5겹 가로 바 → 통합 4단계 바(단계 + 그 단계의 화면 칩) + 컴팩트 1줄 툴바
B. CSS 깨짐 2건 — 03 탭이 거대한 원형으로 부풀던 문제(그리드 늘어남), 06 AI 버튼 글자 잘림
C. 개발자 용어 제거 — 설정·클라우드·약관·업데이트 소식·푸터
D. 배지·칩 다이어트 — 헤더 LIVE 배지 0개, 사이드바 글자 태그 숨김
E. 06 썸네일 배틀룸 — /api/yt/search 로 실제 유튜브 상위 3개 + 내 시안 끼워 비교, 실패 시 정직한 폴백
F. 보존 — 금칙어 0건 · sw 캐시 4.3.0 · 기존 기능 유지

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v43.py
"""
import functools
import http.server
import json
import os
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

YT_ITEMS = [
    {"videoId": "aaaaaaaaaaa", "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa",
     "title": "24시 빨래방에서 하룻밤 — 진짜 위생 상태", "channelTitle": "밤샘탐사대",
     "publishedAt": "2026-11-28T10:00:00Z", "thumb": "https://i.ytimg.com/vi/aaaaaaaaaaa/mqdefault.jpg",
     "views": 91000, "viewsText": "9만회", "duration": "12:04"},
    {"videoId": "bbbbbbbbbbb", "url": "https://www.youtube.com/watch?v=bbbbbbbbbbb",
     "title": "동네 빨래방 3곳 일주일 비교", "channelTitle": "생활밀착 실험실",
     "publishedAt": "2026-11-21T10:00:00Z", "thumb": "https://i.ytimg.com/vi/bbbbbbbbbbb/mqdefault.jpg",
     "views": 240000, "viewsText": "24만회", "duration": "18:22"},
    {"videoId": "ccccccccccc", "url": "https://www.youtube.com/watch?v=ccccccccccc",
     "title": "빨래방 사장님이 알려주는 최악의 실수", "channelTitle": "세탁의신",
     "publishedAt": "2026-10-02T10:00:00Z", "thumb": "https://i.ytimg.com/vi/ccccccccccc/mqdefault.jpg",
     "views": 1200000, "viewsText": "120만회", "duration": "9:41"},
]

# ---------------------------------------------------------------- worker harness
JS_LOAD_WORKER = r"""
async () => {
  const txt = await (await fetch('/_worker.js', {cache: 'no-store'})).text();
  const marker = '/* ============================================================\n   Cloudflare Pages';
  const cut = txt.indexOf(marker);
  const body = cut > 0 ? txt.slice(0, cut) : txt;
  const factory = new Function(body + '\nreturn { handleApi, handleYtSearch, ytDurationText, RL_CAP, YT_SEARCH_TTL };');
  window.__W = factory();
  return { ok: true, cut: cut > 0 };
}
"""

JS_YT_SEARCH = r"""
async (mode) => {
  const seen = [];
  const realFetch = window.fetch;
  window.fetch = async (u, opt) => {
    const url = String(u);
    seen.push(url);
    if (mode === 'quota') {
      return new Response(JSON.stringify({ error: { message: 'quota', errors: [{ reason: 'quotaExceeded' }] } }), { status: 403, headers: { 'content-type': 'application/json' } });
    }
    if (mode === 'api401' && url.indexOf('/youtube/v3/search') >= 0) {
      return new Response(JSON.stringify({ error: { message: 'API keys are not supported by this API.', errors: [{ reason: 'authError' }] } }), { status: 401, headers: { 'content-type': 'application/json' } });
    }
    if (mode === 'api401' && url.indexOf('/youtubei/v1/search') >= 0) {
      const mk = (id, title, ch, views, len, ago) => ({ videoRenderer: { videoId: id,
        title: { runs: [{ text: title }] }, ownerText: { runs: [{ text: ch }] },
        viewCountText: { simpleText: views }, lengthText: { simpleText: len }, publishedTimeText: { simpleText: ago } } });
      return new Response(JSON.stringify({ contents: { twoColumnSearchResultsRenderer: { primaryContents: { sectionListRenderer: { contents: [
        { itemSectionRenderer: { contents: [
          mk('innertube001', '24시 빨래방 실제 검색 1', '공개검색채널', '조회수 1,234,567회', '11:11', '3일 전'),
          mk('innertube002', '24시 빨래방 실제 검색 2', '공개검색채널2', '조회수 9,876회', '7:07', '2주 전'),
          mk('innertube003', '24시 빨래방 실제 검색 3', '공개검색채널3', '조회수 42회', '2:02', '1개월 전'),
          mk('innertube004', '24시 빨래방 실제 검색 4', '공개검색채널4', '조회수 5,000회', '5:05', '1년 전')
        ] } }
      ] } } } } }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    if (mode === 'bothfail') {
      return new Response(JSON.stringify({ error: { message: 'nope', errors: [{ reason: 'authError' }] } }), { status: 401, headers: { 'content-type': 'application/json' } });
    }
    if (url.indexOf('/youtube/v3/search') >= 0) {
      return new Response(JSON.stringify({
        items: [
          { id: { videoId: 'aaaaaaaaaaa' }, snippet: { title: '24시 빨래방에서 하룻밤', channelTitle: '밤샘탐사대', channelId: 'UC1', publishedAt: '2026-11-28T10:00:00Z' } },
          { id: { videoId: 'bbbbbbbbbbb' }, snippet: { title: '동네 빨래방 3곳 일주일 비교', channelTitle: '생활밀착 실험실', channelId: 'UC2', publishedAt: '2026-11-21T10:00:00Z' } },
          { id: { videoId: 'ccccccccccc' }, snippet: { title: '빨래방 사장님이 알려주는 실수', channelTitle: '세탁의신', channelId: 'UC3', publishedAt: '2026-10-02T10:00:00Z' } }
        ],
        nextPageToken: 'NEXTPAGE'
      }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    if (url.indexOf('/youtube/v3/videos') >= 0) {
      return new Response(JSON.stringify({
        items: [
          { id: 'aaaaaaaaaaa', statistics: { viewCount: '91000' }, contentDetails: { duration: 'PT12M4S' } },
          { id: 'bbbbbbbbbbb', statistics: { viewCount: '2400000' }, contentDetails: { duration: 'PT1H2M3S' } },
          { id: 'ccccccccccc', statistics: { viewCount: '1200' }, contentDetails: { duration: 'PT9M41S' } }
        ]
      }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } });
  };
  try {
    const q = encodeURIComponent('24시 빨래방' + (mode && mode !== 'ok' ? ' ' + mode : ''));
    const req = new Request('https://zzirit.pages.dev/api/yt/search?q=' + q + '&n=3');
    const res = await __W.handleApi(req, { YOUTUBE_API_KEY: 'test-key' });
    const body = await res.json();
    const callsFirst = seen.length;
    // 같은 요청은 메모리 캐시로 두 번째 호출에서 유튜브를 다시 부르지 않는다
    const res2 = await __W.handleApi(new Request('https://zzirit.pages.dev/api/yt/search?q=' + q + '&n=3'), { YOUTUBE_API_KEY: 'test-key' });
    const body2 = await res2.json();
    const empty = await __W.handleApi(new Request('https://zzirit.pages.dev/api/yt/search?q=' + encodeURIComponent('   ')), { YOUTUBE_API_KEY: 'test-key' });
    const emptyBody = await empty.json();
    const noKey = await __W.handleApi(new Request('https://zzirit.pages.dev/api/yt/search?q=abc'), {});
    const noKeyBody = await noKey.json();
    return {
      status: res.status, body, body2,
      emptyStatus: empty.status, emptyBody,
      noKeyStatus: noKey.status, noKeyBody,
      calls: seen.length, callsFirst, seen,
      cap: __W.RL_CAP['/api/yt/search'],
      ttl: __W.YT_SEARCH_TTL,
      dur: [__W.ytDurationText('PT12M4S'), __W.ytDurationText('PT1H2M3S'), __W.ytDurationText('PT9M41S')]
    };
  } finally {
    window.fetch = realFetch;
  }
}
"""

JS_YT_QUOTA = r"""
async () => {
  const realFetch = window.fetch;
  window.fetch = async (u) => new Response(JSON.stringify({ error: { message: 'quota', errors: [{ reason: 'quotaExceeded' }] } }), { status: 403, headers: { 'content-type': 'application/json' } });
  try {
    const res = await __W.handleApi(new Request('https://zzirit.pages.dev/api/yt/search?q=' + encodeURIComponent('할당량테스트') + '&n=3'), { YOUTUBE_API_KEY: 'k' });
    const body = await res.json();
    return { status: res.status, body };
  } finally {
    window.fetch = realFetch;
  }
}
"""


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port

    print("[0] 소스 보존")
    check("sw 캐시 4.3.1", "const VERSION = 'zziritpd-4.5.1'" in SW, SW[:120])
    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in INDEX)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in INDEX)
    for name, src in [("index.html", INDEX), ("_worker.js", WORKER), ("worker-api.js", WORKER_API), ("sw.js", SW)]:
        low = src.lower()
        check("금칙어 0건 · " + name, "피클" not in src and "pickle" not in low)
    check("YOUTUBE_API_KEY 리터럴 없음(index)", "YOUTUBE_API_KEY" not in INDEX)
    check("서버 /api/yt/search 라우트", "path === '/api/yt/search'" in WORKER_API and "path === '/api/yt/search'" in WORKER)
    check("검색 캐시 TTL 상수", "YT_SEARCH_TTL = 1800" in WORKER_API)
    check("검색 rate limit 20", "'/api/yt/search': 20" in WORKER_API)
    check("health capability yt-search-rivals", "yt-search-rivals" in WORKER_API and "yt-search-rivals" in WORKER)
    check("공개 검색 폴백 탑재", "innertubeSearch" in WORKER_API and "innertubeSearch" in WORKER and "yt-search-innertube" in WORKER)
    check("통합 단계 바 마크업", 'class="ws-bar"' in INDEX or "bar.className = 'ws-bar'" in INDEX)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, permissions=["clipboard-read", "clipboard-write"])
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)[:220]))
        pg.on("console", lambda m: errors.append("console:" + m.text[:180]) if m.type == "error" and "yt/search" not in m.text else None)

        search_calls = []

        def yt_route(route):
            search_calls.append(route.request.url)
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "source": "youtube-data-api · search", "items": YT_ITEMS, "nextPageToken": "TOK2"}, ensure_ascii=False))

        pg.route("**/api/yt/search*", yt_route)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1200)
        check("첫 화면 오류 0", not errors, errors[:3])

        print("\n[A] 작업실 통합 4단계 바 · 컴팩트 툴바")
        pg.click(".rail [data-nav='flow']")
        pg.wait_for_timeout(700)
        bar = pg.evaluate("""() => {
          const b = document.querySelector('#panel-flow .ws-bar');
          if (!b) return null;
          const r = b.getBoundingClientRect();
          const steps = [...b.querySelectorAll('.ws-step b')].map(x => x.textContent);
          const tabs = b.querySelector('.fl-tabs');
          const tr = tabs ? tabs.getBoundingClientRect() : null;
          return { h: Math.round(r.height), steps, hasTabs: !!tabs, tabH: tr ? Math.round(tr.height) : 0,
                   tabsInBar: !!(tabs && tabs.closest('.ws-bar')),
                   singleTabs: document.querySelectorAll('#panel-flow .fl-tabs').length };
        }""")
        check("통합 바 존재", bar is not None, bar)
        check("4단계 이름 유지", bar and bar["steps"] == ["소재·기획", "런다운(큐시트)", "업로드 전 점검", "업로드 후 복기"], bar and bar["steps"])
        check("화면 칩이 같은 바 안", bar and bar["hasTabs"] and bar["tabsInBar"], bar)
        check("작업실 화면 칩 1벌만", bar and bar["singleTabs"] == 1, bar and bar["singleTabs"])
        check("통합 바 높이 80px 이하", bar and bar["h"] <= 80, bar and bar["h"])
        toolbar = pg.evaluate("() => { const t = document.querySelector('#panel-flow .fl-top'); const r = t.getBoundingClientRect(); return { h: Math.round(r.height), btns: [...t.querySelectorAll('.fl-btn')].map(b => b.textContent.trim()) }; }")
        check("툴바 한 줄(48px 이하)", toolbar["h"] <= 48, toolbar["h"])
        check("토글은 짧은 이름 그대로 유지", toolbar["btns"] == ["가이드", "시크릿", "블러"], toolbar["btns"])
        check("실시간 미러 토글 유지", pg.locator("#flMirrorToggle").count() == 1)
        pg.click('[data-flmat="동네 24시 빨래방"]')
        pg.wait_for_timeout(300)
        check("안 겹침 점수 유지", pg.inner_text("#flDedupe").endswith("점"), pg.inner_text("#flDedupe"))

        pg.click('#panel-flow .fl-tab[data-fltab="cue"]')
        pg.wait_for_timeout(400)
        check("칩 → 02 촬영 순서표 본문", pg.evaluate("() => !document.querySelector('[data-flbody=\"cue\"]').hidden"))
        pg.click('#panel-flow .fl-tab[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        check("칩 → 03 미리보기·대본 본문", pg.evaluate("() => !document.querySelector('[data-flbody=\"preview\"]').hidden"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v43-flow-desktop.png"))

        print("\n[B] CSS 깨짐 2건")
        tabs = pg.evaluate("""() => [...document.querySelectorAll('#panel-flow .fl-tab')].map(t => { const r = t.getBoundingClientRect(); return { h: Math.round(r.height), w: Math.round(r.width), sel: t.getAttribute('aria-selected') }; })""")
        hs = [t["h"] for t in tabs]
        check("03 활성 탭이 부풉지 않음", max(hs) - min(hs) <= 2 and max(hs) <= 34, tabs)
        check("03 활성 탭도 같은 줄 높이", len(set(hs)) == 1, hs)

        pg.click(".rail [data-nav='thumbnail']")
        pg.wait_for_timeout(700)
        btn = pg.evaluate("""() => {
          const card = document.querySelector('#panel-thumbnail .form-card');
          const b = document.querySelector('#aiThumb');
          const cr = card.getBoundingClientRect(), br = b.getBoundingClientRect();
          return { text: b.innerText.replace(/\\s+/g,' ').trim(), right: Math.round(br.right), cardRight: Math.round(cr.right),
                   scrollW: b.scrollWidth, clientW: b.clientWidth, h: Math.round(br.height) };
        }""")
        check("AI 버튼 글자 온전", btn["text"].endswith("AI 시선·가독성 분석"), btn["text"])
        check("AI 버튼이 카드 밖으로 넘치지 않음", btn["right"] <= btn["cardRight"] + 1, btn)
        check("AI 버튼 글자 잘림 없음", btn["scrollW"] <= btn["clientW"] + 1, btn)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v43-thumb-desktop.png"))

        print("\n[E] 06 실제 유튜브 경쟁 썸네일")
        check("경쟁 썸네일 카드 존재", pg.locator("#rivalsCard").count() == 1)
        pg.fill("#rivalsQuery", "24시 빨래방")
        pg.click("#rivalsGo")
        pg.wait_for_timeout(800)
        check("검색 요청 1회", len(search_calls) == 1, search_calls[:2])
        check("요청 q·n 파라미터", search_calls and "q=24%EC%8B%9C" in search_calls[0] and "n=3" in search_calls[0], search_calls[:1])
        grid = pg.evaluate("() => [...document.querySelectorAll('#rivalsGrid .rv-card')].map(c => ({ mine: c.classList.contains('mine'), img: (c.querySelector('img')||{}).src || '', title: (c.querySelector('b')||{}).textContent || '' }))")
        check("경쟁 3 + 내 시안 1", len(grid) == 4, grid)
        check("내 시안이 가운데", grid and grid[1]["mine"] is True and not grid[0]["mine"] and not grid[2]["mine"], [g["mine"] for g in grid])
        check("실제 썸네일 URL 3개", len([g for g in grid if "ytimg.com" in g["img"]]) == 3, [g["img"] for g in grid])
        feed = pg.evaluate("""() => {
          const cards = [...document.querySelectorAll('#phoneFeed .vcard')];
          return { n: cards.length, real: cards.filter(c => c.querySelector('img[src*=\"ytimg\"]')).length,
                   minePos: cards.findIndex(c => c.classList.contains('mine')),
                   links: cards.filter(c => c.tagName === 'A').length };
        }""")
        check("폰 피드 = 실제 3 + 내 1", feed["n"] == 4 and feed["real"] == 3, feed)
        check("폰 피드 사이에 내 썸네일", feed["minePos"] == 1, feed)
        check("실제 영상 카드는 유튜브 링크", feed["links"] == 3, feed)
        note = pg.inner_text("#rivalsNote")
        check("검색어·개수 안내", "24시 빨래방" in note and "상위 3개" in note, note)
        check("실시간 표시", "유튜브 실시간" in pg.inner_text("#rivalsSrc"))
        check("다른 3개 버튼 활성", pg.evaluate("() => !document.querySelector('#rivalsMore').disabled"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v43-thumb-rivals.png"))

        # 다음 페이지
        pg.click("#rivalsMore")
        pg.wait_for_timeout(700)
        check("다른 3개는 pageToken으로 이어 받음", len(search_calls) == 2 and "pt=TOK2" in search_calls[1], search_calls[1:])

        # 실패 폴백
        pg.unroute("**/api/yt/search*")
        pg.route("**/api/yt/search*", lambda r: r.fulfill(status=502, content_type="application/json",
                                                          body=json.dumps({"ok": False, "code": "youtube_failed", "error": "유튜브 검색에 실패했습니다."}, ensure_ascii=False)))
        pg.click("#rivalsGo")
        pg.wait_for_timeout(700)
        fb_note = pg.inner_text("#rivalsNote")
        check("폴백 안내 문구 그대로", "실시간 검색을 불러오지 못해 예시 카드를 표시합니다" in fb_note, fb_note)
        check("폴백이면 예시 카드", pg.locator("#rivalsGrid .rv-card").count() == 0, pg.locator("#rivalsGrid .rv-card").count())
        check("폴백 폰 피드 유지", pg.locator("#phoneFeed .vcard").count() >= 4, pg.locator("#phoneFeed .vcard").count())
        check("폴백 표시", "예시 카드" in pg.inner_text("#rivalsSrc"))

        print("\n[C] 개발자 용어 0건")
        terms = ["PBKDF2", "Cloudflare D1", "localStorage", "AES-GCM", "랜덤 솔트", "SHA-256"]
        body_text = pg.evaluate("() => document.body.innerText")
        for t in terms:
            check("본문에 %s 없음" % t, t not in body_text)
        footer = pg.inner_text(".app-footer")
        check("푸터 안심 문구(암호화·이 기기)", "암호화" in footer and "이 기기에 자동 저장" in footer, footer[:200])
        check("푸터 '따로 저장하지 않습니다'", "따로 저장하지 않습니다" in footer)
        for opener, mid in [("ZZIRIT.openSettings()", "settingsModal"), ("ZZIRIT.openCloud()", "cloudModal"),
                            ("ZZIRIT.openNews()", "newsModal"), ("document.getElementById('footLegal').click()", "legalModal")]:
            pg.evaluate(opener)
            pg.wait_for_timeout(280)
            txt = pg.evaluate("(id) => (document.getElementById(id) || {}).textContent || ''", mid)
            bad = [t for t in terms if t in txt]
            check("%s 개발자 용어 0건" % mid, not bad, bad)
            if mid == "cloudModal":
                check("클라우드에 '운영자도 볼 수 없습니다'", "운영자도 볼 수 없습니다" in txt, txt[:160])
            pg.evaluate("(id) => { const el = document.getElementById(id); if (el) el.hidden = true; }", mid)
            pg.wait_for_timeout(120)

        print("\n[D] 배지 다이어트")
        check("헤더 LIVE 배지 0개", pg.locator(".head-badges .badge.live-badge").count() == 0)
        check("대문 LIVE 표시 제거", pg.locator(".crumb .live").count() == 0)
        idx = pg.evaluate("""() => {
          const tags = [...document.querySelectorAll('.rail .nav-item .idx.tag')];
          return { n: tags.length, shown: tags.filter(t => getComputedStyle(t).display !== 'none').length,
                   nums: [...document.querySelectorAll('.rail .nav-item .idx:not(.tag)')].filter(t => getComputedStyle(t).display !== 'none').length };
        }""")
        check("사이드바 글자 태그(CH·EP·S) 숨김", idx["n"] >= 3 and idx["shown"] == 0, idx)
        check("사이드바 숫자 번호도 정리(v4.4)", idx["nums"] == 0, idx)

        print("\n[F] 서버 — /api/yt/search")
        pg.evaluate(JS_LOAD_WORKER)
        res = pg.evaluate(JS_YT_SEARCH, "ok")
        check("정상 200", res["status"] == 200, res.get("status"))
        check("영상 3개", len(res["body"].get("items", [])) == 3, res["body"].get("items"))
        it0 = (res["body"].get("items") or [{}])[0]
        check("썸네일 URL", it0.get("thumb") == "https://i.ytimg.com/vi/aaaaaaaaaaa/mqdefault.jpg", it0.get("thumb"))
        check("제목·채널", it0.get("title") and it0.get("channelTitle") == "밤샘탐사대", it0)
        check("조회수 표기", [x.get("viewsText") for x in res["body"]["items"]] == ["9만회", "240만회", "1천회"], [x.get("viewsText") for x in res["body"]["items"]])
        check("길이 표기", [x.get("duration") for x in res["body"]["items"]] == ["12:04", "1:02:03", "9:41"], [x.get("duration") for x in res["body"]["items"]])
        check("다음 페이지 토큰", res["body"].get("nextPageToken") == "NEXTPAGE", res["body"].get("nextPageToken"))
        check("duration 파서(초/분/시)", res["dur"] == ["12:04", "1:02:03", "9:41"], res["dur"])
        check("두 번째 호출은 캐시", len(res["body2"].get("items", [])) == 3 and res["body2"].get("cached") in ("memory", "edge"), res["body2"].get("cached"))
        check("첫 요청은 유튜브 호출 2회(검색+통계)만", res["callsFirst"] == 2, res.get("seen"))
        check("빈 검색어 400", res["emptyStatus"] == 400 and res["emptyBody"].get("code") == "missing_query", res["emptyBody"])
        check("키 없으면 공개 검색으로 시도(501 아님)", res["noKeyStatus"] in (200, 502), res["noKeyBody"])
        check("rate limit 상수 20", res["cap"] == 20, res["cap"])
        check("캐시 TTL 30분", res["ttl"] == 1800, res["ttl"])
        fb = pg.evaluate(JS_YT_SEARCH, "api401")
        check("키 401이면 공개 검색으로 이어 받음", fb["status"] == 200 and fb["body"].get("source") == "youtube-public-search", [fb["status"], fb["body"].get("source")])
        check("공개 검색도 3개", len(fb["body"].get("items", [])) == 3, len(fb["body"].get("items", [])))
        ic = (fb["body"].get("items") or [{}])[0]
        check("공개 검색 썸네일·제목", ic.get("thumb", "").endswith("/innertube001/mqdefault.jpg") and "실제 검색 1" in (ic.get("title") or ""), ic)
        check("공개 검색 조회수 표기", ic.get("viewsText") == "123만회", ic.get("viewsText"))
        check("공개 검색 상대 시간", any(x.get("publishedText") == "3일 전" for x in fb["body"]["items"]), [x.get("publishedText") for x in fb["body"]["items"]])
        check("공개 검색 다음 페이지 off 토큰", fb["body"].get("nextPageToken") == "off:3", fb["body"].get("nextPageToken"))
        bf = pg.evaluate(JS_YT_SEARCH, "bothfail")
        check("둘 다 실패하면 502", bf["status"] == 502 and bf["body"].get("code") == "youtube_failed", [bf["status"], bf["body"].get("code")])
        q = pg.evaluate(JS_YT_QUOTA)
        check("할당량 초과 429", q["status"] == 429 and q["body"].get("code") == "quota_exceeded", q)
        check("할당량 안내 문구", "할당량" in (q["body"].get("error") or ""), q["body"].get("error"))

        print("\n[G] 모바일 390px")
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        mp = mctx.new_page()
        merr = []
        mp.on("pageerror", lambda e: merr.append(str(e)[:200]))
        mp.goto(base + "/index.html", wait_until="load")
        mp.wait_for_timeout(900)
        mp.click(".m-tabbar [data-tab='workspace']")
        mp.wait_for_timeout(700)
        m = mp.evaluate("""() => {
          const bar = document.querySelector('#panel-flow .ws-bar');
          const r = bar ? bar.getBoundingClientRect() : null;
          return { visible: !!(bar && getComputedStyle(bar).display !== 'none' && r.height > 0), h: r ? Math.round(r.height) : 0,
                   overflow: document.documentElement.scrollWidth - window.innerWidth };
        }""")
        check("모바일 통합 바 보임", m["visible"], m)
        check("모바일 가로 넘침 없음", m["overflow"] <= 2, m["overflow"])
        check("모바일 통합 바 80px 이하", m["h"] <= 80, m["h"])
        mp.click("#panel-flow .fl-tab[data-fltab='cue']")
        mp.wait_for_timeout(400)
        check("모바일 칩 전환", mp.evaluate("() => !document.querySelector('[data-flbody=\"cue\"]').hidden"))
        mp.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v43-flow-mobile.png"))
        check("모바일 JS 오류 0", not merr, merr[:2])

        browser.close()

    print("\n" + "=" * 60)
    print("PASS %d · FAIL %d" % (len(passed), len(failed)))
    if failed:
        for n, d in failed:
            print("  ✗", n, "→", str(d)[:300])
        raise SystemExit(1)
    print("ALL PASS")
    httpd.shutdown()


if __name__ == "__main__":
    main()
