#!/usr/bin/env python3
"""
찌릿PD v3.0 검증 — 06 Vision LIVE · 07 실시간 트렌드 LIVE · 09 AI 미션 LIVE ·
10 유튜브 URL 자동 추출 · 자동 학습 PD 메모 · 암호화 백업(.zzirit) · 공유 링크
실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v30.py
"""
import base64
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


VISION_TEXT = """## ① 모바일 가독성 점수
가독성 점수: 62/100
- “3년” 글자는 340px에서도 읽히지만 오른쪽 아래 작은 설명은 뭉개집니다.
## ② 시선이 먼저 가는 곳
- 왼쪽 위 노란 “3년” 스탬프 → 밝기 대비가 가장 큽니다.
## ③ 배경에 묻히는 텍스트·요소
- 제품 하단 흰 글씨가 밝은 조리대 위에서 사라집니다.
## ④ 클릭률을 높일 수정 3가지
1. 문구를 5자 이내로 줄이고 어두운 박스를 깔기
2. 제품을 1.2배 키우고 배경을 흐리게
3. 오른쪽 아래 로고 제거
## ⑤ 유지할 강점
- 얼굴 없이도 결과물이 크게 보이는 구성
"""

OCEAN_JSON = {"cards": [
    {"cat": "테크", "kw": "AI 음성 메모 요약 비교", "sub": "회의록 3분 만에 만드는 법",
     "why": "미국 인기 급상승에는 있지만 한국 인기 차트에는 비슷한 영상이 없습니다.",
     "evidence": [{"region": "US", "title": "I tested 5 AI note takers", "views": 812345}],
     "krGap": "없음", "guide": ["1일: 폰 녹음 30분 비교", "2일: 오역 사례 3개", "3일: 무료 순서 정리"],
     "titles": ["회의록 3분", "AI 요약 비교"], "risk": "앱 가입 유도 과하면 광고"},
    {"cat": "일상", "kw": "1평 수납 재배치", "sub": "가구 안 사고 넓히기",
     "why": "일본 인기 급상승. 한국 인기 차트에는 없음.",
     "evidence": [{"region": "JP", "title": "6畳部屋改造", "views": 421000}],
     "krGap": "없음", "guide": ["1일: 실측", "2일: 전후 촬영", "3일: 편집"],
     "titles": ["1평이 2평", "가구 0원"], "risk": "구조 변경 오해 주의"},
    {"cat": "게임", "kw": "한 손 클라우드 게임", "sub": "이동 중 세팅",
     "why": "미국 커뮤니티에서 반복 질문.",
     "evidence": [{"region": "US", "title": "One hand cloud gaming setup", "views": 220000}],
     "krGap": "없음", "guide": ["1일: 거치대 3종", "2일: 지하철 테스트", "3일: 정리"],
     "titles": ["한 손 게임", "이동 중 세팅"], "risk": "데이터 요금"}
]}

MISSIONS_JSON = {"missions": [
    {"type": "돌발 미션", "icon": "🛒", "title": "편의점에서 가장 이상한 음료 사오기",
     "desc": "지금 편의점으로 가서 본 적 없는 음료를 골라 첫 한 입 반응을 컷 없이 찍는다.",
     "level": "★☆☆", "time": "5분", "prep": "지갑", "why": "20분째 잡담이라 몸을 움직여야 리듬이 바뀐다."},
    {"type": "시청자 투표", "icon": "🗳️", "title": "다음 10분 컨셉 투표",
     "desc": "조용히 / 텐션 높게 / 무표정 중 하나를 채팅으로 30초 투표해 그 컨셉만 유지한다.",
     "level": "★★☆", "time": "10분", "prep": "없음", "why": "판단을 시청자에게 넘기면 채팅이 살아난다."},
    {"type": "위기 탈출", "icon": "🔄", "title": "주제 강제 전환",
     "desc": "“갑자기 생각났는데”로 전혀 다른 이야기를 시작하고 그 전환을 편집점으로 쓴다.",
     "level": "★☆☆", "time": "30초", "prep": "없음", "why": "늘어지는 구간을 끊는 가장 빠른 방법."}
]}

SHORTS_AI = """## 구간 1~3
구간 1: [00:40~01:05] - "첫 실패의 순간"
구간 2: [03:10~03:35] - "결국 다 엎은 장면"
구간 3: [05:00~05:28] - "반전"
## 초반 2초 자막 3안
1. "이거 사지 마세요"
"""

TRENDS = {"ok": True, "source": "youtube-data-api", "fetchedAt": "2026-11-30T11:20:00.000Z", "total": 4,
          "regions": {
              "US": {"region": "US", "ok": True, "items": [
                  {"region": "US", "videoId": "a1", "url": "https://www.youtube.com/watch?v=a1", "title": "I tested 5 AI note takers", "channelTitle": "TechLab", "categoryId": "28", "category": "Science & Technology", "publishedAt": "2026-11-29", "views": 812345, "likes": 12000, "comments": 800, "tags": [], "description": ""},
                  {"region": "US", "videoId": "a2", "url": "https://www.youtube.com/watch?v=a2", "title": "One hand cloud gaming setup", "channelTitle": "CloudGamer", "categoryId": "20", "category": "Gaming", "publishedAt": "2026-11-28", "views": 220000, "likes": 3000, "comments": 120, "tags": [], "description": ""}]},
              "JP": {"region": "JP", "ok": True, "items": [
                  {"region": "JP", "videoId": "b1", "url": "https://www.youtube.com/watch?v=b1", "title": "6畳部屋改造", "channelTitle": "RoomClip", "categoryId": "22", "category": "People & Blogs", "publishedAt": "2026-11-27", "views": 421000, "likes": 8000, "comments": 300, "tags": [], "description": ""}]},
              "KR": {"region": "KR", "ok": True, "items": [
                  {"region": "KR", "videoId": "c1", "url": "https://www.youtube.com/watch?v=c1", "title": "요즘 유행하는 카페 투어", "channelTitle": "일상브이로그", "categoryId": "22", "category": "People & Blogs", "publishedAt": "2026-11-30", "views": 900000, "likes": 20000, "comments": 900, "tags": [], "description": ""}]}
          }}

CONTEXT = {"ok": True, "source": "youtube-data-api + timedtext", "fetchedAt": "2026-11-30T11:25:00.000Z",
           "video": {"videoId": "vid12345678", "url": "https://www.youtube.com/watch?v=vid12345678", "title": "3년 쓴 에어프라이어 최후", "channelTitle": "자취밥상", "publishedAt": "2026-11-20", "duration": 742, "durationLabel": "12:22", "views": 96000, "likes": 3100, "comments": 188, "description": "00:00 인트로\n00:40 첫 시도\n03:10 실패"},
           "chapters": [{"t": 0, "label": "인트로", "from": "설명"}, {"t": 40, "label": "첫 시도", "from": "설명"}, {"t": 190, "label": "실패", "from": "설명"}],
           "transcript": {"lines": [{"t": 0, "text": "오늘은 3년 쓴 에어프라이어를 분해합니다."}, {"t": 40, "text": "근데 이게 왜 이러지?"}, {"t": 190, "text": "결국 다 엎었습니다."}], "source": "공개 자막 (ko)", "language": "ko", "auto": False, "count": 3},
           "transcriptReason": "",
           "comments": ["01:40 여기서 소름 돋았어요", "2편 언제 나와요"], "commentsDisabled": False,
           "commentHighlights": ["01:40 여기서 소름 돋았어요"],
           "contextText": "[영상] 3년 쓴 에어프라이어 최후\n[채널] 자취밥상 · 2026-11-20 · 길이 12:22 · 조회 96,000\n\n[설명]\n00:00 인트로\n00:40 첫 시도\n03:10 실패\n\n[챕터·타임코드]\n0:00 인트로 (설명)\n0:40 첫 시도 (설명)\n3:10 실패 (설명)\n\n[자막 — 공개 자막 (ko)]\n0:00 오늘은 3년 쓴 에어프라이어를 분해합니다.\n0:40 근데 이게 왜 이러지?\n3:10 결국 다 엎었습니다.\n\n[인기 댓글 중 타임코드·반응이 있는 것]\n- 01:40 여기서 소름 돋았어요"}


def cards(pg):
    return pg.eval_on_selector_all("#memoList .memo-item", "els=>els.map(e=>e.innerText.replace(/\\n/g,' '))")


def run_worker_sandbox(pg, base):
    """_worker.js를 페이지 안에서 실행해 서버 로직(/api/trends·/api/video-context·이미지 변환)을 검증한다."""
    print("\n[8] 서버(_worker.js) 로직 — 실제 응답 파싱")
    pg.goto(base.replace("/index.html", "/tests/sandbox.html"), wait_until="load")
    res = pg.evaluate("""async () => {
      const src = await (await fetch('../_worker.js')).text();
      const cut = src.indexOf('export default {');
      const factory = new Function(src.slice(0, cut) + '; return { handleApi };');
      const W = factory();
      const out = { calls: [] };
      const json = (obj, status) => new Response(JSON.stringify(obj), { status: status || 200, headers: { 'content-type': 'application/json' } });
      const popular = { items: [
        { id: 'u1', snippet: { title: 'AI note takers test', channelTitle: 'TechLab', categoryId: '28', publishedAt: '2026-11-29T01:00:00Z', tags: ['ai'], description: 'desc' }, statistics: { viewCount: '812345', likeCount: '12000', commentCount: '800' } },
        { id: 'u2', snippet: { title: 'One hand cloud gaming', channelTitle: 'CloudGamer', categoryId: '20', publishedAt: '2026-11-28T01:00:00Z', tags: [], description: 'desc2' }, statistics: { viewCount: '220000' } }
      ] };
      const videoBody = { items: [{ id: 'vid12345678', snippet: { title: '3년 쓴 에어프라이어 최후', channelTitle: '자취밥상', publishedAt: '2026-11-20T00:00:00Z', description: '00:00 인트로\\n00:40 첫 시도\\n03:10 실패', tags: ['에어프라이어'] }, contentDetails: { duration: 'PT12M22S' }, statistics: { viewCount: '96000', likeCount: '3100', commentCount: '188' } }] };
      const comments = { items: [{ snippet: { topLevelComment: { snippet: { textDisplay: '01:40 여기서 소름 돋았어요' } } } }, { snippet: { topLevelComment: { snippet: { textDisplay: '2편 언제 나오나요' } } } }] };
      const watchHtml = '<html><script>var ytInitialPlayerResponse = {"captions":{"playerCaptionsTracklistRenderer":{"captionTracks":[{"baseUrl":"https://www.youtube.com/api/timedtext?v=vid12345678&lang=ko","languageCode":"ko","kind":"asr"}]}}};</script></html>';
      const timed = { events: [{ tStartMs: 1000, segs: [{ utf8: '오늘은 3년 쓴' }, { utf8: ' 에어프라이어' }] }, { tStartMs: 41000, segs: [{ utf8: '근데 이게 왜' }] }] };
      window.fetch = async (url, opts) => {
        const u = String(url);
        out.calls.push({ url: u, body: opts && opts.body ? String(opts.body) : '' });
        if (u.includes('videoCategories')) return json({ items: [{ id: '28', snippet: { title: 'Science & Technology' } }, { id: '20', snippet: { title: 'Gaming' } }, { id: '22', snippet: { title: 'People & Blogs' } }] });
        if (u.includes('chart=mostPopular')) return json(popular);
        if (u.includes('/commentThreads')) return json(comments);
        if (u.includes('/videos?')) return json(videoBody);
        if (u.includes('youtube.com/watch')) return new Response(watchHtml, { status: 200, headers: { 'content-type': 'text/html' } });
        if (u.includes('timedtext')) return json(timed);
        if (u.includes('generativelanguage')) return json({ candidates: [{ content: { parts: [{ text: 'OK' }] } }] });
        return json({ error: { message: 'unexpected ' + u, errors: [{ reason: 'x' }] } }, 404);
      };
      const env = { YOUTUBE_API_KEY: 'yt-key', GEMINI_API_KEY: 'g-key', ASSETS: { fetch: () => new Response('asset') } };
      const h = await W.handleApi(new Request('https://x/api/health'), env);
      out.health = await h.json();
      const t = await W.handleApi(new Request('https://x/api/trends?region=US,JP&max=10'), env);
      out.trends = await (t.json());
      const v = await W.handleApi(new Request('https://x/api/video-context?url=https://www.youtube.com/watch?v=vid12345678'), env);
      out.ctx = await (v.json());
      const img = 'data:image/jpeg;base64,' + 'A'.repeat(400);
      const g = await W.handleApi(new Request('https://x/api/generate', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ prompt: '이미지를 봐라', image: { mimeType: 'image/jpeg', data: img } }) }), env);
      out.gen = await g.json();
      const bad = await W.handleApi(new Request('https://x/api/generate', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ prompt: 'x', image: { mimeType: 'text/plain', data: 'abc' } }) }), env);
      out.badStatus = bad.status;
      out.badBody = await bad.json();
      return out;
    }""")
    check("health version 3.6", res["health"].get("version") == "4.5.1", res["health"])
    eps = res["health"].get("endpoints") or []
    check("health에 /api/trends·/api/video-context", "/api/trends" in eps and "/api/video-context" in eps, eps)
    check("health capability vision", "vision" in (res["health"].get("capabilities") or []), res["health"])
    tr = res["trends"]
    check("트렌드: 국가 2개·영상 4개", tr.get("ok") and tr.get("total") == 4 and set((tr.get("regions") or {}).keys()) == {"US", "JP"},
          {k: (v.get("items") and len(v["items"])) for k, v in (tr.get("regions") or {}).items()})
    us = (tr.get("regions") or {}).get("US", {}).get("items") or []
    check("트렌드: 카테고리 이름 매핑", us and us[0].get("category") == "Science & Technology", us[:1])
    check("트렌드: 실제 제목·조회수·링크", us and us[0].get("title") == "AI note takers test" and us[0].get("views") == 812345 and us[0].get("url", "").endswith("u1"), us[:1])
    ctx = res["ctx"]
    check("영상정보: 제목·길이", ctx.get("video", {}).get("title") == "3년 쓴 에어프라이어 최후" and ctx.get("video", {}).get("duration") == 742, ctx.get("video"))
    check("영상정보: 설명에서 챕터 3개", len(ctx.get("chapters") or []) >= 3, ctx.get("chapters"))
    check("영상정보: 자막(timedtext) 파싱", (ctx.get("transcript") or {}).get("count") == 2 and "에어프라이어" in (ctx.get("transcript") or {}).get("lines", [{}])[0].get("text", ""), ctx.get("transcript"))
    check("영상정보: 댓글 타임코드 하이라이트", "01:40" in (ctx.get("contextText") or ""), (ctx.get("contextText") or "")[:80])
    check("영상정보: contextText에 타임코드", "[챕터·타임코드]" in (ctx.get("contextText") or "") and "0:40" in (ctx.get("contextText") or ""))
    gen_call = [c for c in res["calls"] if "generativelanguage" in c["url"]]
    body = json.loads(gen_call[-1]["body"]) if gen_call else {}
    parts = (body.get("contents") or [{}])[0].get("parts") or []
    check("이미지 → Gemini inlineData 변환", any("inlineData" in p for p in parts), parts[:2])
    inl = [p["inlineData"] for p in parts if "inlineData" in p]
    check("inlineData mimeType image/jpeg", inl and inl[0].get("mimeType") == "image/jpeg", inl[:1])
    check("이미지 응답 images=1", res["gen"].get("images") == 1, res["gen"])
    check("이미지 아닌 MIME 거부(400)", res["badStatus"] == 400, res["badBody"])


def run():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html" % port

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR", accept_downloads=True)
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        prompts = []

        def api(route):
            req = route.request
            url = req.url
            if req.method == "GET":
                if "/api/trends" in url:
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(TRENDS, ensure_ascii=False))
                    return
                if "/api/video-context" in url:
                    route.fulfill(status=200, content_type="application/json", body=json.dumps(CONTEXT, ensure_ascii=False))
                    return
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "hasYoutubeKey": True}))
                return
            body = req.post_data or ""
            prompts.append(body)
            text = VISION_TEXT
            if "인기 급상승" in body:
                text = json.dumps(OCEAN_JSON, ensure_ascii=False)
            elif "돌발 미션 3개" in body:
                text = json.dumps(MISSIONS_JSON, ensure_ascii=False)
            elif "도파민 구간" in body:
                text = SHORTS_AI
            elif "장기 기억을 관리하는 PD" in body:
                text = json.dumps({"items": [{"kind": "success", "text": "결과물을 먼저 보여주는 구성이 이 채널에서 잘 먹힌다"}]}, ensure_ascii=False)
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "text": text, "model": "gemini-3.1-flash-lite",
                                           "images": 1 if '"images"' in body else 0}, ensure_ascii=False))

        pg.route("**/api/**", api)
        pg.goto(base + "?server=1", wait_until="load")
        pg.wait_for_timeout(1000)

        print("\n[1] 06 썸네일 — Gemini Vision 실제 이미지 분석")
        check("사이드바 LAB 태그 제거", pg.locator(".rail .nav-item .mtag.lab").count() == 0)
        check("도구 카드 06 LIVE 배지 제거(v4.4)", "LIVE" not in pg.eval_on_selector("#toolGrid .tool-card[data-nav='thumbnail']", "e=>e.innerText"))
        check("도구 카드 06 이름 유지", "썸네일 배틀룸" in pg.eval_on_selector("#toolGrid .tool-card[data-nav='thumbnail']", "e=>e.innerText"))
        badge = pg.inner_text("#panel-thumbnail .panel-tags")
        check("06 패널 배지 AI 이미지 분석", "AI 이미지 분석" in badge, badge)
        pg.click(".rail [data-nav='thumbnail']")
        pg.wait_for_timeout(400)
        check("AI 분석 버튼 존재", pg.locator("#aiThumb").count() == 1)
        pg.set_input_files("#thumbInput", "/workspace/.cache/test-photo.jpg")
        pg.wait_for_timeout(900)
        pg.fill("#t-title", "3년 쓴 에어프라이어, 지금 버리세요")
        pg.click("#aiThumb")
        pg.wait_for_selector("#out-thumbnail article.md", timeout=20000)
        pg.wait_for_timeout(300)
        out = pg.inner_text("#out-thumbnail")
        check("AI 점수 카드", "62" in out and "AI 가독성" in out, out[:120])
        check("시선·묻히는 텍스트·수정 3가지 렌더", "시선이 먼저" in out and "묻히는" in out and "수정 3가지" in out)
        check("결과 상태 표시", "이미지를 분석" in pg.inner_text("#thumbAiStatus"), pg.inner_text("#thumbAiStatus"))
        vision_req = [x for x in prompts if '"images"' in x]
        check("이미지가 서버로 전송됨(base64)", bool(vision_req) and any("/9j/" in x for x in vision_req), len(vision_req))
        check("프롬프트에 제목·모바일 기준", bool(vision_req) and "340px" in vision_req[0] and "에어프라이어" in vision_req[0])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-thumb.png"))

        print("\n[2] 07 블루오션 — 실제 YouTube 트렌드 LIVE")
        pg.click(".rail [data-nav='ocean']")
        pg.wait_for_selector("#oceanGrid .ocean-card h3", timeout=25000)
        pg.wait_for_timeout(600)
        titles = pg.eval_on_selector_all("#oceanGrid .ocean-card h3", "e=>e.map(x=>x.textContent)")
        check("실데이터 기반 카드 3개", len(titles) == 3, titles)
        check("LAB 문구·데모 데이터 제거", "데모" not in pg.inner_text("#panel-ocean"),
              pg.inner_text("#panel-ocean")[:160])
        bar = pg.inner_text("#oceanLiveText")
        check("실시간 인기 개수 표시", "4개" in bar and "AI 빈틈 각도" in bar, bar)
        check("근거 영상 링크(실제 URL)", pg.eval_on_selector_all("#oceanGrid .ev-src a", "e=>e.map(x=>x.href)")[:2]
              == ["https://www.youtube.com/watch?v=a1", "https://www.youtube.com/watch?v=b1"])
        check("한국 인기 차트 비교 표시", "한국 인기 차트" in pg.inner_text("#panel-ocean"))
        trend_req = [x for x in prompts if "인기 급상승" in x]
        check("AI 프롬프트에 실제 트렌드 제목", bool(trend_req) and "I tested 5 AI note takers" in trend_req[0] and "6畳部屋改造" in trend_req[0])
        check("AI 프롬프트에 한국 인기 목록", bool(trend_req) and "카페 투어" in trend_req[0])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-ocean.png"))
        # 카테고리 필터
        pg.click("#oceanTabs [data-cat='게임']")
        pg.wait_for_timeout(300)
        check("카테고리 필터(게임)", "한 손 클라우드 게임" in pg.inner_text("#oceanGrid"))
        pg.click("#oceanTabs [data-cat='전체']")
        pg.wait_for_timeout(200)

        print("\n[3] 09 예능 작가 — 서버 AI 돌발 미션")
        pg.click(".rail [data-nav='quest']")
        pg.wait_for_timeout(300)
        check("09 패널 태그 유지(v4.3 배지 다이어트)", "AI 미션" in pg.inner_text("#panel-quest .panel-tags"))
        pg.fill("#q-situation", "자취방 브이로그, 20분째 잡담")
        pg.click("#aiQuest")
        pg.wait_for_selector("#aiMissions .ai-mission .am-t", timeout=20000)
        pg.wait_for_timeout(300)
        ms = pg.eval_on_selector_all("#aiMissions .am-t", "e=>e.map(x=>x.textContent)")
        check("미션 3개 렌더", len(ms) == 3, ms)
        check("유형 3종 표시", "돌발" in pg.inner_text("#aiMissions") and "투표" in pg.inner_text("#aiMissions") and "위기" in pg.inner_text("#aiMissions"))
        mission_req = [x for x in prompts if "돌발 미션 3개" in x]
        check("프롬프트에 촬영 상황", bool(mission_req) and "20분째 잡담" in mission_req[0])
        pg.click("#aiMissions [data-use-mission='1']")
        pg.wait_for_timeout(300)
        check("미션 카드 적용", pg.inner_text("#qTitle") == "다음 10분 컨셉 투표", pg.inner_text("#qTitle"))
        check("기록에 저장", "다음 10분 컨셉 투표" in pg.inner_text("#questLog"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-quest.png"))

        print("\n[4] 10 쇼츠 — 유튜브 URL 자동 추출")
        pg.click(".rail [data-nav='shorts']")
        pg.wait_for_timeout(300)
        check("URL 입력·불러오기 버튼", pg.locator("#sh-url").count() == 1 and pg.locator("#shLoad").count() == 1)
        pg.fill("#sh-url", "https://www.youtube.com/watch?v=vid12345678")
        pg.click("#shLoad")
        pg.wait_for_selector("#out-shorts article.md", timeout=25000)
        pg.wait_for_timeout(400)
        script = pg.input_value("#sh-script")
        check("대본란에 자막·챕터 자동 채움", "[자막 — 공개 자막 (ko)]" in script and "0:40 근데 이게 왜 이러지?" in script, script[:120])
        info = pg.inner_text("#shLoadInfo")
        check("불러온 정보 표시(자막 출처·챕터·댓글)", "공개 자막" in info and "챕터 3개" in info and "댓글 2개" in info, info)
        short_req = [x for x in prompts if "도파민 구간" in x]
        check("프롬프트에 영상 제목·자막 출처", bool(short_req) and "3년 쓴 에어프라이어 최후" in short_req[0] and "공개 자막 (ko)" in short_req[0])
        check("결과 렌더", "구간" in pg.inner_text("#out-shorts"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-shorts.png"))

        print("\n[5] 자동 학습 PD 메모")
        pg.click(".rail [data-nav='channel']")
        pg.wait_for_timeout(500)
        items = cards(pg)
        check("도구 실행으로 기억 자동 누적", len(items) >= 3, items[:4])
        check("종류·출처 표시", "취향" in pg.inner_text("#memoList") or "선호 포맷" in pg.inner_text("#memoList"))
        check("자동 학습 토글 기본 켜짐", pg.eval_on_selector("#memoAuto", "e=>e.checked"))
        pg.fill("#memoText", "20만 원 이하 실험만 한다")
        pg.select_option("#memoKind", "note")
        pg.click("#memoAddBtn")
        pg.wait_for_timeout(300)
        check("직접 추가", "20만 원 이하 실험만 한다" in pg.inner_text("#memoList"))
        stored = json.loads(pg.evaluate("localStorage.getItem('zziritpd.pdmemo.v1')"))
        check("메모가 localStorage에 저장", any("20만 원" in (x.get("text") or "") for x in stored.get("items", [])), stored.get("items", [])[:2])
        # 수정
        pg.click("#memoList [data-memo-edit]")
        pg.wait_for_timeout(200)
        inp = pg.locator("#memoList input[data-memo-input]").first
        inp.fill("20만 원 이하 실험만 하고, 3만 원 소품까지 허용")
        inp.press("Enter")
        pg.wait_for_timeout(300)
        check("기억 수정", "3만 원 소품까지 허용" in pg.inner_text("#memoList"))
        # 삭제
        before = len(cards(pg))
        pg.click("#memoList [data-memo-del]")
        pg.wait_for_timeout(300)
        check("기억 삭제", len(cards(pg)) == before - 1, (before, len(cards(pg))))
        pg.fill("#memoText", "얼굴 클로즈업은 쓰지 않는다")
        pg.select_option("#memoKind", "taboo")
        pg.click("#memoAddBtn")
        pg.wait_for_timeout(300)
        # 모든 프롬프트 주입 확인
        pg.click(".rail [data-nav='script']")
        pg.wait_for_timeout(300)
        pg.fill("#panel-script [name='topic']", "자취 조명 바꾸기")
        pg.click("#panel-script [data-submit]")
        pg.wait_for_selector("#out-script article.md", timeout=25000)
        pg.wait_for_timeout(300)
        gen_req = [x for x in prompts if "런다운" in x or "콜드 오픈" in x]
        check("생성 프롬프트에 PD 메모 주입", bool(gen_req) and "[PD 메모" in gen_req[-1], (gen_req[-1][:0] if gen_req else ""))
        check("메모 문구가 프롬프트에 실제 포함", bool(gen_req) and "얼굴 클로즈업은 쓰지 않는다" in gen_req[-1], (gen_req[-1][-300:] if gen_req else ""))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-memo.png"))

        print("\n[6] 암호화 백업(.zzirit) · 복원")
        pg.click(".rail [data-nav='toolbox']")
        pg.wait_for_timeout(400)
        check("작업실 보관함 카드", pg.locator("#workroom").count() == 1)
        pg.click("#settingsBtn")
        pg.wait_for_timeout(300)
        pg.click("#settingsBackup summary, #settingsBackup")
        pg.wait_for_timeout(200)
        pg.click("#wrEncrypt")
        pg.wait_for_timeout(300)
        check("암호화 모달", pg.is_visible("#encModal"))
        pg.fill("#encPw", "short")
        pg.click("#encGo")
        pg.wait_for_timeout(300)
        check("짧은 비밀번호 거부", "8자" in pg.inner_text("#encStatus"), pg.inner_text("#encStatus"))
        pg.fill("#encPw", "zzirit1234")
        pg.fill("#encPw2", "zzirit9999")
        pg.click("#encGo")
        pg.wait_for_timeout(300)
        check("비밀번호 확인 불일치 거부", "같지 않" in pg.inner_text("#encStatus"), pg.inner_text("#encStatus"))
        pg.fill("#encPw2", "zzirit1234")
        with pg.expect_download(timeout=20000) as di:
            pg.click("#encGo")
        dl = di.value
        path = os.path.join(SHOT_DIR, "zzirit-pd-v30-backup.zzirit")
        dl.save_as(path)
        pg.wait_for_timeout(1200)
        check("파일 확장자 .zzirit", dl.suggested_filename.endswith(".zzirit"), dl.suggested_filename)
        obj = json.load(open(path, encoding="utf-8"))
        check("AES-GCM + PBKDF2 15만 회", obj.get("cipher", {}).get("name") == "AES-GCM"
              and obj.get("kdf", {}).get("name") == "PBKDF2" and obj.get("kdf", {}).get("iterations") == 150000, obj.get("kdf"))
        check("본문이 암호문(평문 노출 없음)", "20만 원" not in json.dumps(obj, ensure_ascii=False) and len(obj.get("data", "")) > 100)
        pg.wait_for_timeout(400)
        pg.set_input_files("#wrImportFile", path)
        pg.wait_for_timeout(600)
        check("암호화 파일 복원 모달", pg.is_visible("#encModal") and "복원" in pg.inner_text("#encTitle"))
        pg.fill("#encPw", "wrongpass1")
        pg.click("#encGo")
        pg.wait_for_timeout(900)
        check("틀린 비밀번호 거부", "맞지 않" in pg.inner_text("#encStatus"), pg.inner_text("#encStatus"))
        pg.fill("#encPw", "zzirit1234")
        pg.click("#encGo")
        pg.wait_for_timeout(1200)
        check("올바른 비밀번호로 복원", "복원" in pg.inner_text("#encStatus"), pg.inner_text("#encStatus"))
        check("복원 후 메모 유지", "20만 원" in pg.inner_text("#memoList") or pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.pdmemo.v1')||'{}').items||[]).length") > 0)

        pg.click("#closeSettings")
        pg.wait_for_timeout(300)

        print("\n[7] 공유 링크")
        pg.click(".rail [data-nav='shorts']")
        pg.wait_for_timeout(300)
        check("결과 카드마다 공유 버튼", pg.locator("#panel-shorts [data-act='share']").count() == 1)
        pg.click("#panel-shorts [data-act='share']")
        pg.wait_for_timeout(500)
        check("공유 모달", pg.is_visible("#shareModal"))
        link = pg.input_value("#shareLinkText")
        check("공유 링크에 #plan= 포함", "#plan=" in link and len(link) > 80, link[:70])
        pg2 = ctx.new_page()
        err2 = []
        pg2.on("pageerror", lambda e: err2.append(str(e)))
        pg2.goto(link, wait_until="load")
        pg2.wait_for_timeout(1200)
        check("받은 링크에서 기획안 열람", pg2.is_visible("#shareModal") and "구간" in pg2.inner_text("#shareBody"))
        pg2.click("#shareSave")
        pg2.wait_for_timeout(700)
        check("내 작업실에 저장", pg2.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').history||[]).some(h=>h.engine==='shared')"))
        check("공유 페이지 콘솔 오류 0", not err2, err2[:2])
        pg.click("#shareClose")
        pg.wait_for_timeout(200)

        run_worker_sandbox(pg, base)

        print("\n[9] 버전 · 정직성 · 모바일")
        pg.goto(base + "?server=1", wait_until="load")
        pg.wait_for_timeout(800)
        check("첫 화면 버전 배너 없음(v3.2)", pg.locator("#verStrip").count() == 0)
        check("푸터 v4.3", "v4.5" in pg.inner_text(".foot-ver"))
        legal = pg.inner_text(".app-footer .legal")
        check("푸터에 암호화·서버 미저장 안내", "암호화" in legal and "저장하지 않습니다" in legal and "AES-GCM" not in legal, legal[:200])
        pg.click("#footLegal")
        pg.wait_for_timeout(300)
        modal = pg.inner_text("#legalModal")
        check("약관에 보안·암호화 항목", "암호화 백업" in modal and "운영자도 볼 수 없습니다" in modal, modal[:200])
        pg.click("#legalClose")
        pg.wait_for_timeout(200)
        sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
        check("sw zziritpd-4.5.1", "zziritpd-4.5.1" in sw)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in html)
        leak = []
        for fn in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest", "tools/build_pages_worker.py"):
            txt = open(os.path.join(ROOT, fn), encoding="utf-8").read().lower()
            if BAN_KO in txt or BAN_EN in txt:
                leak.append(fn)
        # 테스트 파일은 0건 검증 문구 자체를 담아야 하므로 대외 산출물만 본다
        check("대외 파일에 금칙어 0건", not leak, leak)
        check("데모/가짜 카드 문구 없음", "데모 데이터 안내" not in html and "시뮬레이터(예시)" not in html)
        for w in (390, 360):
            pg.set_viewport_size({"width": w, "height": 880})
            pg.wait_for_timeout(300)
            sw2 = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check("가로 스크롤 없음 %dpx" % w, sw2[0] <= sw2[1] + 1, sw2)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v30-mobile.png"), full_page=True)
        check("콘솔 오류 0", not errors, errors[:3])

        ctx.close()
        b.close()
    httpd.shutdown()

    print("\n=== 결과: %d 통과 / %d 실패 ===" % (len(passed), len(failed)))
    for n, d in failed:
        print("  FAIL:", n, "→", str(d)[:200])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(run())
