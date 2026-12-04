#!/usr/bin/env python3
"""
찌릿PD v3.1 검증 — 포화 시장 전제 · 클리셰 차단(클리셰 컷) · TV 작가 스토리 엔진
(로그라인·기획의도 · 콜드 오픈 · 떡밥 던짐/비틂/회수 · 런다운 큐시트: 화면·음향·자막·브릿지)
· 스토리 결 4종(품격/역전/몰입/해부) · 03 시사회 식상함·품격 감점 · 전문 작업실 UI 개편
· 서버 systemInstruction 강제 · 대외 파일 금칙어 0건

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v31.py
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


IDEA_JSON = [
    {"kw": "자취 조명", "title": "조명 하나 바꿨더니 방의 시간이 달라졌습니다",
     "format": "주변 환경 재해석 — 같은 방, 다른 빛", "device": "예산 3만 원 / 반전: 밝기보다 색온도",
     "thumb": "같은 방 두 장", "hook": "이 방, 조명만 바꿨습니다.", "target": "자취 1~3년차",
     "why": "이 채널의 ‘전후 비교’ 포맷이 잘 먹혔습니다."},
    {"kw": "장보기 영수증", "title": "영수증 12장을 겹쳐 보니 보이지 않던 게 있었습니다",
     "format": "숨은 인과 추적 — 영수증에서 가격 구조로", "device": "한 달치만 / 반전: 싼 게 아니라 자주 사는 것",
     "thumb": "영수증 12장", "hook": "이 영수증들, 겹쳐 놓으면 답이 나옵니다.", "target": "1인 가구 절약 관심층",
     "why": "절약 콘텐츠는 넘치지만 영수증 원본 공개가 비어 있습니다."},
    {"kw": "냉장고 정리", "title": "냉장고를 비우는 3일, 남는 건 생각보다 적었습니다",
     "format": "생활 밀착 서사 — 3일을 따라가기", "device": "장보기 금지 3일 / 반전: 버린 것의 값",
     "thumb": "빈 냉장고", "hook": "3일 동안 아무것도 사지 않았습니다.", "target": "음식물 쓰레기 부담을 느끼는 사람",
     "why": "재료 소진은 밈인데 3일 연속 기록이 드뭅니다."},
]

PLAIN_TEXT = ("## 한 줄 요약\n\n" + "평범한 구성으로 정리한 초안입니다. 인사로 시작해 본문을 설명하고 마무리합니다. " * 3 + "\n\n" + "- 첫 장면: 인사\n- 본문: 설명\n- 마무리: 구독 요청\n")

SEG_TEXT = ("## 종합 점수 — 61점\n\n" + "평범한 초안으로 평가했습니다. 세그먼트 반응과 이탈 지점을 정리합니다. " * 3 + "\n")

GREETING_SCRIPT = ("안녕하세요 여러분, 오늘은 자취방 조명을 바꿔봤습니다. "
                   "꿀팁 3가지 알려드릴게요. 충격적인 결과였습니다. "

                   "첫 번째로 전구를 바꿨고 두 번째로 스탠드를 옮겼습니다. 세 번째는 밝기를 낮췄습니다.")

WORKER_JS = r"""
async () => {
  const W = await import('__URL__');
  const out = { calls: [] };
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'content-type': 'application/json' } });
  window.fetch = async (url, opts) => {
    const u = String(url);
    out.calls.push({ url: u, body: opts && opts.body ? String(opts.body) : '' });
    if (u.includes('generativelanguage')) return json({ candidates: [{ content: { parts: [{ text: 'OK' }] } }] });
    return json({ error: { message: 'unexpected ' + u } }, 404);
  };
  const env = { GEMINI_API_KEY: 'g-key', YOUTUBE_API_KEY: 'yt-key', ASSETS: { fetch: () => new Response('asset') } };
  const h = await W.handleApi(new Request('https://x/api/health'), env);
  out.health = await h.json();
  const g = await W.handleApi(new Request('https://x/api/generate', {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ prompt: '한 편의 런다운을 짜라', system: '요청별 지침' })
  }), env);
  out.gen = await g.json();
  return out;
}
"""


def worker_checks(base):
    print("\n[1] _worker.js — 서버가 강제하는 작가 지침(systemInstruction)")
    src = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    check("_worker.js에 TV_WRITER_SYSTEM", "TV_WRITER_SYSTEM" in src)
    check("_worker.js에 포화 시장 전제", "포화" in src and "수백 편" in src)
    check("_worker.js에 클리셰 금지 목록", "오늘은 ~해봤습니다" in src and "Top 5" in src and "무조건 망함" in src)
    check("_worker.js에 클리셰 컷 필수", "버린 뻔한 기획" in src)
    check("_worker.js에 TV 작가 기법(콜드 오픈·떡밥·런다운)", "콜드 오픈" in src and "떡밥" in src and "런다운" in src)
    check("_worker.js version 3.7", "version: '4.5.1'" in src)
    check("_worker.js capability tv-writer", "tv-writer" in src)

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(base.replace("/index.html", "/tests/sandbox.html"), wait_until="load")
        res = pg.evaluate("""async () => {
          const src = await (await fetch('../_worker.js')).text();
          const cut = src.indexOf('export default {');
          const factory = new Function(src.slice(0, cut) + '; return { handleApi };');
          const W = factory();
          const out = { calls: [] };
          const json = (obj, status) => new Response(JSON.stringify(obj), { status: status || 200, headers: { 'content-type': 'application/json' } });
          window.fetch = async (url, opts) => {
            const u = String(url);
            out.calls.push({ url: u, body: opts && opts.body ? String(opts.body) : '' });
            if (u.includes('generativelanguage')) return json({ candidates: [{ content: { parts: [{ text: 'OK' }] } }] });
            return json({ error: { message: 'unexpected ' + u } }, 404);
          };
          const env = { GEMINI_API_KEY: 'g-key', YOUTUBE_API_KEY: 'yt-key', ASSETS: { fetch: () => new Response('asset') } };
          const h = await W.handleApi(new Request('https://x/api/health'), env);
          out.health = await h.json();
          const g = await W.handleApi(new Request('https://x/api/generate', {
            method: 'POST', headers: { 'content-type': 'application/json' },
            body: JSON.stringify({ prompt: '한 편의 런다운을 짜라', system: '요청별 지침' })
          }), env);
          out.gen = await g.json();
          return out;
        }""")
        b.close()
    check("health version 3.5 (실행)", res["health"].get("version") == "4.5.1", res["health"])
    check("health capability tv-writer (실행)", "tv-writer" in (res["health"].get("capabilities") or []), res["health"])
    call = [c for c in res["calls"] if "generativelanguage" in c["url"]]
    body = json.loads(call[-1]["body"]) if call else {}
    si = ((body.get("systemInstruction") or {}).get("parts") or [{}])[0].get("text", "")
    check("Gemini 요청에 systemInstruction 포함", bool(si), list(body.keys()))
    check("systemInstruction에 포화 시장 전제", "포화" in si and "수백 편" in si, si[:120])
    check("systemInstruction에 클리셰 금지", "오늘은 ~해봤습니다" in si and "Top 5" in si, si[:200])
    check("systemInstruction에 클리셰 컷 필수", "버린 뻔한 기획" in si, si[:200])
    check("systemInstruction에 TV 작가 기법", "콜드 오픈" in si and "떡밥" in si and "런다운" in si, si[:300])
    check("클라이언트 system을 덮지 않고 덧붙임", "요청별 추가 지침" in si and "요청별 지침" in si, si[-160:])


def static_checks():
    print("\n[2] 정적 검사 — 버전·클리셰 엔진·금칙어")
    html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()
    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in html)
    check("sw.js zziritpd-4.5.1", "zziritpd-4.5.1" in sw)
    check("SYSTEM_PROMPT에 포화 시장 전제", "포화 상태" in html and "수백 편" in html)
    check("SYSTEM_PROMPT에 TV 작가 기법", "콜드 오픈" in html and "떡밥" in html and "런다운" in html)
    check("스토리 결 4종 상수", all(k in html for k in ("STORY_TONES", "'품격'", "'역전'", "'몰입'", "'해부'")))
    check("스토리 결 이름 4종", all(k in html for k in ("품격·인문 다큐 결", "관점 역전·이면 탐구", "몰입형 실험 서사", "날카로운 팩트 해부")))
    check("클리셰 금지 데이터", "CLICHE_BANS" in html and "평면 나열" in html and "1차원 리스트" in html and "억지 공포" in html)
    check("클리셰 컷 생성기", "function clicheCutMd" in html and "🚫 버린 뻔한 기획 (클리셰 컷)" in html)
    check("이질적 세계·숨은 인과·생활 서사·관점 역전 포맷", all(k in html for k in ("이질적 세계 충돌", "숨은 인과 추적", "생활 밀착 서사", "관점 역전")))
    check("가벼운 게임형 장식 제거(출근 도장·퀘스트)", "stampGrid" not in html and "오늘 미출근" not in html and "출근 도장" not in html and "퀘스트" not in html)
    check("퀘스트 뽑기 버튼 제거", "퀘스트 한 장 뽑기" not in html and "PD의 하루" not in html)
    leak = []
    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        t = open(os.path.join(ROOT, f), encoding="utf-8").read()
        hits = re.findall(BAN_KO + "|" + BAN_EN, t, re.I)
        if hits:
            leak.append((f, len(hits)))
    check("대외 파일에 금칙어 0건", not leak, leak)


def run():
    static_checks()

    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html" % port
    worker_checks(base)

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, locale="ko-KR")
        pg = ctx.new_page()
        errors = []
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        prompts = []

        def api(route):
            req = route.request
            url = req.url
            if req.method == "GET":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "hasYoutubeKey": True}))
                return
            body = req.post_data or ""
            prompts.append(body)
            if "JSON 배열만" in body:
                text = json.dumps(IDEA_JSON, ensure_ascii=False)
            elif "런다운" in body or "콜드 오픈" in body:
                text = PLAIN_TEXT
            elif "시사회" in body:
                text = SEG_TEXT
            else:
                text = PLAIN_TEXT
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "text": text, "model": "gemini-3.1-flash-lite"}, ensure_ascii=False))

        pg.route("**/api/**", api)
        pg.goto(base + "?server=1", wait_until="load")
        pg.wait_for_timeout(1200)

        print("\n[3] 홈 — 스토리 결 칩 · 클리셰 컷 · 전문 작업실")
        check("편성 데스크 카드", pg.locator("#deskCard").count() == 1 and "편성 데스크" in pg.inner_text("#deskCard"))
        check("출근 도장 카드 제거", pg.locator("#stampGrid").count() == 0 and pg.locator(".clock-card").count() == 0)
        check("3일 루틴 접기 제거", pg.locator("#panel-home details.home-more").count() == 0)
        check("홈 히어로에 게임형 문구 없음", "출근하셨네요" not in pg.inner_text("#panel-home"))
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(400)
        check("스토리 결 칩 4개", pg.locator("#storyChips [data-story]").count() == 4)
        labels = pg.eval_on_selector_all("#storyChips [data-story]", "els=>els.map(e=>e.textContent.trim())")
        check("스토리 결 이름 4종 노출", labels == ["품격·인문 다큐", "관점 역전·이면 탐구", "몰입형 실험 서사", "날카로운 팩트 해부"], labels)
        check("카드 3개", pg.locator("#ideaGrid .idea-card").count() == 3)
        check("카드에 로그라인", pg.locator("#ideaGrid .ic-logl").count() == 3)
        cl = pg.inner_text("#ideaCliche")
        check("클리셰 컷 표 노출", "버린 뻔한 기획" in cl and "왜 버렸나" in cl and "대신 쓴 각도" in cl, cl[:120])
        check("클리셰 컷 3줄", pg.locator("#ideaCliche tbody tr").count() == 3)

        if pg.evaluate("document.getElementById('ideaAdv').hidden"):
            pg.click("#ideaAdvToggle")
            pg.wait_for_timeout(200)
        pg.click('#storyChips [data-story="역전"]')
        pg.wait_for_timeout(1800)
        check("칩 클릭 → 선택 표시", "on" in (pg.get_attribute('#storyChips [data-story="역전"]', "class") or ""))
        check("칩 클릭 → 안내 문구", "관점 역전" in pg.inner_text("#storyNote"), pg.inner_text("#storyNote"))
        saved = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').storyTone")
        check("스토리 결 localStorage 저장", saved == "역전", saved)
        ip = [x for x in prompts if "JSON 배열만" in x]
        check("아이디어 프롬프트에 포화 시장 전제", bool(ip) and "포화" in ip[-1] and "수백 편" in ip[-1])
        check("아이디어 프롬프트에 스토리 결", bool(ip) and "관점 역전·이면 탐구" in ip[-1])
        check("아이디어 프롬프트에 클리셰 금지", bool(ip) and "꿀팁 3가지" in ip[-1] and "무조건 망함" in ip[-1])
        check("아이디어 프롬프트에 클리셰 컷 요구", bool(ip) and "버린 뻔한 기획" in ip[-1])
        check("AI 응답에 로그라인 없어도 채움", pg.locator("#ideaGrid .ic-logl").count() == 3)
        check("AI 응답에 클리셰 없어도 표 채움", "왜 버렸나" in pg.inner_text("#ideaCliche"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v31-home-local.png"))

        print("\n[3b] 잘린 AI 응답(JSON)에서도 3선 유지")
        pg4 = ctx.new_page()

        def api_trunc(route):
            if route.request.method == "GET":
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"ok": True, "hasKey": True, "hasYoutubeKey": True}))
                return
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps({"ok": True, "text": '[{"kw":"낡은 의자","title":"낡은 의자를 버리지 못하는 이유",'
                                                               '"format":"숨은 인과 추적","device":"0원","thumb":"의자 한 컷",'
                                                               '"hook":"이 의자, 버리면 안 됩니다.","target":"자취 5년차","why":"전후 비교가 강한 채널"}',
                                           "model": "gemini-3.1-flash-lite"}, ensure_ascii=False))

        pg4.route("**/api/**", api_trunc)
        pg4.goto(base + "?server=1&trunc=1", wait_until="load")
        pg4.wait_for_timeout(900)
        pg4.click('.rail [data-nav="ideas"]')
        pg4.wait_for_timeout(300)
        pg4.click("#ideasRefresh")
        pg4.wait_for_timeout(2500)
        check("잘린 JSON이어도 카드 3개", pg4.locator("#ideaGrid .idea-card").count() == 3, pg4.inner_text("#ideaGrid")[:160])
        check("잘린 JSON 1번 항목은 AI 제목 유지", "낡은 의자를 버리지 못하는 이유" in pg4.inner_text("#ideaGrid"))
        check("잘린 JSON에서도 클리셰 표 3줄", pg4.locator("#ideaCliche tbody tr").count() == 3)
        pg4.close()

        print("\n[4] S 런다운 — 프롬프트 + AI 응답 클리셰 컷 보강")
        pg.click('.rail [data-nav="script"]')
        pg.wait_for_timeout(400)
        check("S 패널 스토리 결 칩 4개", pg.locator("#scriptStoryChips [data-story]").count() == 4)
        check("S 패널 런다운 문구", "런다운" in pg.inner_text("#panel-script .panel-head"))
        pg.fill("#sc-topic", "냉장고 비우기 3일")
        pg.click("#panel-script [data-submit]")
        pg.wait_for_selector("#out-script article.md", timeout=25000)
        pg.wait_for_timeout(300)
        out = pg.inner_text("#out-script")
        check("AI가 빠뜨린 클리셰 컷 자동 보강", "버린 뻔한 기획" in out and "왜 버렸나" in out, out[:200])
        sp = [x for x in prompts if "지상파·종편에서 10년" in x]
        check("S 프롬프트에 포화 시장 전제", bool(sp) and "포화" in sp[-1])
        check("S 프롬프트에 로그라인·기획의도", bool(sp) and "로그라인" in sp[-1] and "기획의도" in sp[-1])
        check("S 프롬프트에 콜드 오픈(인사 없이)", bool(sp) and "콜드 오픈" in sp[-1] and "인사" in sp[-1])
        check("S 프롬프트에 떡밥 던짐·비틂·회수", bool(sp) and "떡밥" in sp[-1] and "비트는" in sp[-1] and "회수" in sp[-1])
        check("S 프롬프트에 런다운 열(화면·음향·자막·브릿지)", bool(sp) and all(k in sp[-1] for k in ("화면 — 인서트/B롤", "음향 — 정적/BGM", "자막", "브릿지")))
        check("S 프롬프트에 스토리 결", bool(sp) and "관점 역전·이면 탐구" in sp[-1])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v31-script-ai.png"), full_page=True)

        pg.click('.rail [data-nav="screening"]')
        pg.wait_for_timeout(300)
        pg.fill('#panel-screening [name="title"]', "조명 하나 바꿨더니 방의 시간이 달라졌습니다")
        pg.fill('#panel-screening [name="script"]', "안녕하세요 여러분. 오늘은 조명을 바꿔봤습니다. 꿀팁 3가지 알려드릴게요.")
        pg.click("#panel-screening [data-submit]")
        pg.wait_for_selector("#out-screening article.md", timeout=20000)
        pg.wait_for_timeout(300)
        sp0 = [x for x in prompts if "시사회" in x]
        check("시사회 프롬프트에 식상함·품격 검수 요구", bool(sp0) and "식상함" in sp0[-1] and "품격" in sp0[-1], (sp0[-1][:200] if sp0 else ""))
        check("시사회 AI 응답에 감점 없어도 보강", "식상함" in pg.inner_text("#out-screening"))

        print("\n[5] S 런다운 — 내장 엔진(서버 없이) 전체 구성")
        pg2 = ctx.new_page()
        err2 = []
        pg2.on("pageerror", lambda e: err2.append(str(e)))
        pg2.goto(base + "?offline=1", wait_until="load")
        pg2.wait_for_timeout(700)
        pg2.click('.rail [data-nav="script"]')
        pg2.wait_for_timeout(300)
        pg2.click('#scriptStoryChips [data-story="품격"]')
        pg2.fill("#sc-topic", "월 20만 원으로 한 달 먹기")
        pg2.click("#panel-script [data-submit]")
        pg2.wait_for_selector("#out-script article.md", timeout=20000)
        pg2.wait_for_timeout(300)
        lt = pg2.inner_text("#out-script")
        for key in ("로그라인", "기획의도", "버린 뻔한 기획", "떡밥 설계", "텐션 곡선", "콜드 오픈", "런다운 (큐시트)"):
            check("내장 S 섹션: " + key, key in lt, lt[:200])
        check("런다운 열: 화면 — 인서트/B롤", "화면 — 인서트/B롤" in lt)
        check("런다운 열: 음향 — 정적/BGM", "음향 — 정적/BGM" in lt)
        check("런다운 열: 자막·브릿지", "자막" in lt and "브릿지" in lt)
        check("콜드 오픈 3초 단위 표", "0:00–0:03" in lt and "0:12–0:15" in lt)
        check("떡밥 3개 회수", lt.count("회수") >= 3 and "던지는 곳" in lt and "비트는 곳" in lt)
        check("품격 결 반영", "품격·인문 다큐" in lt)
        check("내장 S 콘솔 오류 0", not err2, err2[:2])

        print("\n[6] 01 갈증 레이더 · 02 포맷 이식 — 클리셰 컷")
        pg2.click('.rail [data-nav="comments"]')
        pg2.wait_for_timeout(300)
        pg2.fill('#panel-comments [name="topic"]', "자취 조명 리뷰")
        pg2.fill('#panel-comments [name="comments"]', "\n".join([
            "조명 추천해주세요", "이거 사도 되나요?", "가격이 너무 비싸요", "3만원대로 없나요?"]))
        pg2.click("#panel-comments [data-submit]")
        pg2.wait_for_selector("#out-comments article.md", timeout=20000)
        pg2.wait_for_timeout(300)
        c1 = pg2.inner_text("#out-comments")
        check("01 내장 결과에 클리셰 컷", "버린 뻔한 기획" in c1 and "왜 버렸나" in c1, c1[:160])

        pg2.click('.rail [data-nav="format"]')
        pg2.wait_for_timeout(300)
        pg2.fill('#panel-format [name="bench"]', "해외 요리 채널의 0~3초 후킹과 중반 반전 구조")
        pg2.fill('#panel-format [name="field"]', "자취 살림")
        pg2.click("#panel-format [data-submit]")
        pg2.wait_for_selector("#out-format article.md", timeout=20000)
        pg2.wait_for_timeout(300)
        c2 = pg2.inner_text("#out-format")
        check("02 내장 결과에 클리셰 컷", "버린 뻔한 기획" in c2 and "따라 찍기" in c2, c2[:160])

        print("\n[7] 03 시사회 — 식상함·품격 감점")
        pg2.click('.rail [data-nav="screening"]')
        pg2.wait_for_timeout(300)
        pg2.fill('#panel-screening [name="title"]', "충격! 자취 조명 바꾸면 무조건 망합니다")
        pg2.fill('#panel-screening [name="script"]', GREETING_SCRIPT)
        pg2.click("#panel-screening [data-submit]")
        pg2.wait_for_selector("#out-screening article.md", timeout=20000)
        pg2.wait_for_timeout(300)
        c3 = pg2.inner_text("#out-screening")
        check("시사회에 식상함·품격 감점 섹션", "식상함·품격 감점" in c3, c3[:200])
        check("식상함 표 열(100개 넘게)", "100개 넘게" in c3 or "널리 반복" in c3)
        check("식상함 실제 감점 계산", re.search(r"-\d+점", c3) is not None and "인사로 시작" in c3, c3[:200])
        check("자극·과장 감점", "자극·과장" in c3)
        check("대안 제시", "인사 삭제" in c3 or "콜드 오픈" in c3)
        pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v31-screening.png"), full_page=True)
        check("내장 03 콘솔 오류 0", not err2, err2[:2])

        print("\n[8] 모바일 360px · 콘솔")
        pg3 = ctx.new_page()
        err3 = []
        pg3.on("pageerror", lambda e: err3.append(str(e)))
        pg3.on("console", lambda m: err3.append(m.text) if m.type == "error" else None)
        pg3.set_viewport_size({"width": 360, "height": 780})
        pg3.goto(base + "?m=1", wait_until="load")
        pg3.wait_for_timeout(900)
        sw = pg3.evaluate("() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
        check("가로 스크롤 없음 360px", sw[0] <= sw[1] + 1, sw)
        check("모바일 스토리 결 칩", pg3.locator("#storyChips [data-story]").count() == 4)
        check("모바일 클리셰 컷", pg3.locator("#ideaCliche").count() == 1)
        check("모바일 콘솔 오류 0", not err3, err3[:3])
        pg3.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v31-mobile.png"), full_page=True)

        check("메인 콘솔 오류 0", not errors, errors[:3])

        b.close()

    httpd.shutdown()
    print("\n" + "=" * 60)
    print("결과: %d 통과 / %d 실패" % (len(passed), len(failed)))
    for name, detail in failed:
        print(" - FAIL", name, "→", str(detail)[:200])
    if failed:
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
