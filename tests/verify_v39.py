#!/usr/bin/env python3
"""
찌릿PD v3.9 검증 — 구조적 버그 7건
① 내부 ID Output Sanitizer · ② 예상 지표 단일 파생 상태(3곳 동기) ·
③ 썸네일 4-Corner Safe Zone·어절 2줄 · ④ 꼬기 슬라이더 input 즉시 반영 ·
⑤ 텐션 곡선 라벨 충돌 회피·백드롭 · ⑥ 부팅 헬스체크와 라우팅 분리 ·
⑦ 벤치마크 시뮬레이션 배지·툴팁 + 로컬 실시간 미러 ON/OFF

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v39.py
"""
import functools
import http.server
import json
import os
import re
import socketserver
import threading
import time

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


def check(name, cond, detail=""):
    if cond:
        passed.append(name)
        print("  PASS  " + name)
    else:
        failed.append((name, detail))
        print("  FAIL  " + name + ("  → " + str(detail)[:400] if detail else ""))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    health_delay = 0.0

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path.startswith("/api/generate"):
            if self.__class__.health_delay:
                time.sleep(self.__class__.health_delay)
            body = b'{"ok":true,"hasKey":true}'
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return super().do_GET()


def start_server(delay=0.0):
    socketserver.TCPServer.allow_reuse_address = True
    Handler = type("SlowHandler", (QuietHandler,), {"health_delay": delay})
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Handler, directory=ROOT))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def open_flow(page):
    page.evaluate("""() => { const b = Array.from(document.querySelectorAll('[data-nav=\"flow\"]')).find(x => x.offsetParent !== null); if (b) b.click(); }""")
    page.wait_for_timeout(350)


# ---------------------------------------------------------------- 정적
def static_checks():
    print("\n[1] 정적 — 버전 · 7건의 구현 지점")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 3.9", "version: '4.5.1'" in wrk)
    check("worker-api.js version 3.9", "version: '4.5.1'" in api)

    # ① Sanitizer
    check("내부 ID 정규식 (cs|ep|ch|usr|doc|prj|run)", r"\b(cs|ep|ch|usr|doc|prj|run)_[a-z0-9]{6,}\b" in wrk)
    check("UUID 정규식", r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}" in wrk)
    check("jsonResponse가 sanitizeApiPayload를 거침", "JSON.stringify(sanitizeApiPayload(payload))" in wrk and "JSON.stringify(sanitizeApiPayload(payload))" in api)
    check("AI 프롬프트에서 내부 키 제거", "const prompt = stripInternalIds(String(body.prompt || '').trim());" in wrk)
    check("시스템 지침·topic도 정화", "const reqSystem = stripInternalIds" in wrk and "const topic = stripInternalIds" in wrk)
    check("health output-sanitizer", "'output-sanitizer'" in wrk and "'output-sanitizer'" in api)
    check("클라이언트도 프롬프트 정화", "function cleanForAi(" in idx and "prompt: cleanForAi(prompt)" in idx)

    # ② 단일 파생 상태
    check("deriveMetrics(baseMetrics, activeWhatIfSwitches)", "function deriveMetrics(baseMetrics, activeWhatIfSwitches)" in idx)
    check("flMetrics가 deriveMetrics로 위임", "const value = deriveMetrics(base, s);" in idx)
    check("지표 메모이제이션", "flMetricMemo" in idx and "flMetricKey(base, s)" in idx)
    check("What-If 패널 현재값", 'id="flWhatIfNow"' in idx and 'data-flmetric="ctr"' in idx)
    check("피드 카드도 같은 m 사용", "function flFeedCards(f, m)" in idx and "ctr.toFixed(1) + '% · 30초" in idx)
    check("flRenderMetrics가 m 하나로 3곳 갱신", "flSetMetricGroup($('#flWhatIfNow'), m)" in idx and "flRenderFeed(m);" in idx)

    # ③ 썸네일 Safe Zone
    check("4코너 Safe Zone CSS", "padding:14% 8% 20% 8%" in idx and "word-break:keep-all" in idx and "font-size:clamp(16px,2.2vw,28px)" in idx)
    check("타임스탬프 z-index 20", ".fl-thumb .dur{position:absolute;right:var(--fl-thumb-safe);bottom:var(--fl-thumb-safe);z-index:20" in idx)
    check("8px 금지 구역 변수", "--fl-thumb-safe:8px" in idx)
    check("좌상단은 내 영상 배지만", "'<span class=\"fl-badge\">내 영상</span>'" in idx)
    check("포맷 태그는 메타 칩으로 이동", 'class="fl-mchip"' in idx and "포맷 태그 (썸네일 밖 · 제목 아래 메타 칩)" in idx)
    check("어절 단위 2줄 분할", "function flSplitTitle(" in idx and "top_line" in idx and "bottom_line" in idx and "글자 수로 잘라 단어가 잘리는 일이 없게" in idx)
    check("옵션 썸네일에도 카피 레이어", 'data-flthumbframe="' in idx and "flRefreshThumbCopyDom" in idx)

    # ④ 슬라이더
    check("꼬기 슬라이더 input 핸들러", "if (t.id === 'flTwist'){" in idx and "드래그하는 즉시(onInput)" in idx)
    check("input에서 라벨 즉시 갱신", "const twOut = $('#flTwistOut'); if (twOut) twOut.textContent = f.twists + '번';" in idx)

    # ⑤ 텐션 곡선
    check("숫자 라벨 백드롭 rx=4", 'class="lblbd"' in idx and 'rx="4" fill="rgba(8,10,14,.80)"' in idx)
    check("8 이상 아래 · 3 이하 위", "val >= 8 ? 14 : val <= 3 ? -14 : -10" in idx)
    check("첫 X=0 포인트 우측 +10", "const lx = p.x + (i === 0 ? 10 : 0);" in idx)

    # ⑥ 부팅
    init_pos = idx.index("function init(){")
    init_head = idx[init_pos:init_pos + 700]
    check("init 첫머리에 라우팅 연결", "closest('[data-nav]')" in init_head and init_head.index("closest('[data-nav]')") < init_head.index("load();"))
    check("헬스체크는 setTimeout으로 분리", "setTimeout(() => { try{ detectServerAI(); }" in idx)
    check("헬스체크가 렌더를 다시 부르지 않음", "detectServerAI" in idx and "detectServerAI(); renderHome" not in idx)

    # ⑦ 투명성
    check("벤치마크 시뮬레이션 배지", '벤치마크 시뮬레이션' in idx and 'id="flBenchCtr"' in idx and 'id="flBenchRet"' in idx)
    check("안내 툴팁", 'id="flBenchTip"' in idx and 'role="tooltip"' in idx and "실제 유튜브 시청자 데이터가 아니며" in idx)
    check("실시간 미러 토글", 'id="flLocalMirror"' in idx and "실시간 미러 ON/OFF" in idx)
    check("로컬 전용 갱신(서버 호출 없음)", "if (f.localMirror !== false){ flRefreshThumbCopyDom(); flRenderFeed(); }" in idx)
    check("미러 기본 ON 저장", "localMirror: true" in idx)

    for name, txt in (("index.html", idx), ("README.md", open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()),
                      ("worker-api.js", api), ("_worker.js", wrk), ("sw.js", sw)):
        check("금칙어 0 — " + name, BAN_KO not in txt and BAN_EN not in txt.lower())


# ---------------------------------------------------------------- 워커
WORKER_JS = r"""
async () => {
  const src = await (await fetch('../_worker.js')).text();
  const cut = src.indexOf('export default {');
  const W = new Function(src.slice(0, cut) + '; return { handleApi, sanitizeApiPayload, stripInternalIds };')();

  const out = {};
  out.strip = W.stripInternalIds('기획 ep_abc123def 를 열고 ch_zxcvbn12 를 봅니다', '현장 실험 기획');
  out.deep = W.sanitizeApiPayload({
    title: '빨래방 현장 실험',
    items: [{ id: 'ep_abc123def', text: 'ep_abc123def 메모', channel: 'ch_zxcvbn12' }],
    nested: { name: '내 채널', note: 'run_qwerty99 결과', uuid: '123e4567-e89b-12d3-a456-426614174000' }
  });

  const realFetch = window.fetch;
  let seenPrompt = '';
  window.fetch = async (url, opts) => {
    const u = String(url && url.url || url);
    if (u.indexOf('generativelanguage') >= 0) {
      try { const b = JSON.parse(opts.body); seenPrompt = (b.contents && b.contents[0] && b.contents[0].parts[0].text) || ''; } catch(e){}
      return new Response(JSON.stringify({ candidates: [{ content: { parts: [{ text: '결과에는 ep_abc123def 라는 내부 키가 섞여 있습니다.' }] } }] }), { status: 200, headers: { 'content-type': 'application/json' } });
    }
    return realFetch(url, opts);
  };
  const res = await W.handleApi(new Request('https://x.test/api/generate', {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ prompt: 'ep_abc123def 기획을 이어서 써 주세요.', kind: 'script' })
  }), { GEMINI_API_KEY: 'k1' });
  out.generate = await res.json();
  out.seenPrompt = seenPrompt;

  const hres = await W.handleApi(new Request('https://x.test/api/health'), {});
  out.health = await hres.json();
  return out;
}
"""


def worker_checks(base):
    print("\n[2] 워커 — Output Sanitizer · health")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        res = pg.evaluate(WORKER_JS) or {}
        b.close()

    strip = res.get("strip") or ""
    check("문자열 내부 ID 치환", "ep_abc123def" not in strip and "ch_zxcvbn12" not in strip and "현장 실험 기획" in strip, strip)
    deep = json.dumps(res.get("deep") or {}, ensure_ascii=False)
    check("응답 전체에서 내부 ID 0", not re.search(r"\b(cs|ep|ch|usr|doc|prj|run)_[a-z0-9]{6,}\b", deep, re.I), deep)
    check("응답 전체에서 UUID 0", "123e4567-e89b-12d3-a456-426614174000" not in deep, deep)
    check("사람이 읽는 제목으로 치환", "빨래방 현장 실험" in deep and "내 채널" in deep, deep)
    gen = res.get("generate") or {}
    text = str(gen.get("text") or "")
    check("API 응답 text 내부 ID 0", "ep_abc123def" not in text and ("이 기획" in text or "이전 기획" in text), text)
    check("Gemini로 보낸 프롬프트 정화", "ep_abc123def" not in (res.get("seenPrompt") or ""), res.get("seenPrompt"))
    h = res.get("health") or {}
    check("health version 3.9", h.get("version") == "4.5.1", h.get("version"))
    caps = h.get("capabilities") or []
    check("v3.9 capability 3종", all(c in caps for c in ("output-sanitizer", "single-metric-state", "local-mirror")), caps)
    check("기존 capability 유지", all(c in caps for c in ("four-step-flow", "genre-grammar", "angle-dedupe", "progressive-disclosure")), caps)


# ---------------------------------------------------------------- 브라우저
def boot_check(base):
    print("\n[3] 부팅 — 헬스체크 지연 중에도 사이드바 즉시 전환")
    h, port = start_server(delay=1.8)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto("http://127.0.0.1:%d/index.html?server=1" % port, wait_until="domcontentloaded")
        r = pg.evaluate("""() => {
          const t = performance.now();
          document.querySelector('[data-nav="ideas"]').click();
          const panel = document.querySelector('[data-panel="ideas"]');
          return { ms: performance.now() - t, visible: !!(panel && !panel.hidden),
                   chip: document.getElementById('engineChipTxt').textContent };
        }""")
        check("클릭 동기 전환 120ms 이내", r.get("ms", 999) < 120, r)
        check("헬스체크 대기 중에도 기획 화면 표시", r.get("visible") is True, r)
        check("그 순간 배지는 내장 엔진", r.get("chip") == "내장 엔진", r.get("chip"))
        check("부팅 오류 0", not errs, errs[:2])
        pg.wait_for_timeout(2600)
        check("헬스체크 뒤 배지만 서버 AI로 갱신", pg.inner_text("#engineChipTxt") == "서버 AI", pg.inner_text("#engineChipTxt"))
        check("화면은 그대로 기획", pg.is_visible('[data-panel="ideas"]'))
        b.close()
    h.shutdown()


def make_flow(page):
    open_flow(page)
    page.evaluate("document.getElementById('flIdeaAdv').open = true")
    page.click('[data-flmat="동네 24시 빨래방"]')
    page.wait_for_timeout(200)
    page.click("#flIdeaBtn")
    page.wait_for_timeout(1800)
    page.click('[data-flpick="0"]')
    page.wait_for_timeout(350)


def desktop_checks(base):
    print("\n[4] 데스크톱 — 슬라이더 · 지표 3곳 · 썸네일")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.on("console", lambda m: errs.append("console:" + m.text[:160]) if m.type == "error" else None)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(700)
        open_flow(pg)
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        check("작업실 열림", pg.is_visible("#panel-flow"))

        # ④ 슬라이더 input 즉시
        pg.eval_on_selector("#flTwist", "e => { e.value = 10; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        pg.wait_for_timeout(30)
        check("슬라이더 즉시 라벨 '10번'", pg.inner_text("#flTwistOut") == "10번", pg.inner_text("#flTwistOut"))
        check("슬라이더 즉시 '10번 · 극한'", "10번 · 극한" in pg.inner_text("#flTwistTxt"), pg.inner_text("#flTwistTxt"))
        check("슬라이더 즉시 설계도 10단계", pg.locator("#flSteps .fl-step").count() == 10, pg.locator("#flSteps .fl-step").count())
        pg.eval_on_selector("#flTwist", "e => { e.value = 7; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        pg.wait_for_timeout(30)
        check("슬라이더 되돌리면 '7번 · 추천'", "7번 · 추천" in pg.inner_text("#flTwistTxt"), pg.inner_text("#flTwistTxt"))

        # 3안 → 순서표
        pg.click('[data-flmat="동네 24시 빨래방"]')
        pg.wait_for_timeout(150)
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1800)
        check("기획 3안", pg.locator("#flIdeas .fl-idea").count() == 3)
        pg.click('[data-flpick="0"]')
        pg.wait_for_timeout(300)
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1800)
        check("씬 10개", pg.locator("#flScenes .fl-scene").count() == 10, pg.locator("#flScenes .fl-scene").count())

        # ⑤ 텐션 곡선
        pts = pg.locator("#flChart .pt").count()
        check("텐션 곡선 점", pts >= 8, pts)
        lab = pg.evaluate("""() => Array.from(document.querySelectorAll('#flChart .pt')).map(g => {
          const c = g.querySelector('circle'), r = g.querySelector('rect'), t = g.querySelector('text');
          return { cx:+c.getAttribute('cx'), cy:+c.getAttribute('cy'),
                   rx:r?+r.getAttribute('x'):null, ry:r?+r.getAttribute('y'):null, rw:r?+r.getAttribute('width'):null, rh:r?+r.getAttribute('height'):null, rad:r?r.getAttribute('rx'):null,
                   tx:+t.getAttribute('x'), ty:+t.getAttribute('y'), val:t.textContent, anchor:t.getAttribute('text-anchor') };
        })""")
        check("모든 숫자 라벨에 rx=4 백드롭", all(x["rad"] == "4" for x in lab), [x["rad"] for x in lab[:3]])
        check("8 이상은 점 아래(+14)", all(x["ty"] > x["cy"] for x in lab if int(x["val"]) >= 8), [(x["val"], x["cy"], x["ty"]) for x in lab if int(x["val"]) >= 8][:4])
        check("3 이하는 점 위(-14)", all(x["ty"] < x["cy"] for x in lab if int(x["val"]) <= 3), [(x["val"], x["cy"], x["ty"]) for x in lab if int(x["val"]) <= 3][:4])
        check("첫 X=0 라벨 우측 +10", lab and abs(lab[0]["tx"] - (lab[0]["cx"] + 10)) < 1 and lab[0]["anchor"] == "start", lab[0] if lab else None)
        check("백드롭이 라벨을 덮음", all(x["rw"] and x["rx"] <= x["tx"] <= x["rx"] + x["rw"] for x in lab), lab[:2])
        def rect_hits_dot(x):
            near_x = max(x["rx"], x["cx"] - 5.5); far_x = min(x["rx"] + x["rw"], x["cx"] + 5.5)
            near_y = max(x["ry"], x["cy"] - 5.5); far_y = min(x["ry"] + x["rh"], x["cy"] + 5.5)
            return (far_x - near_x) > 0.1 and (far_y - near_y) > 0.1
        check("백드롭이 점·선을 가리지 않음", not any(rect_hits_dot(x) for x in lab), [(x["val"], x["ry"], x["cy"]) for x in lab if rect_hits_dot(x)][:4])

        # ②③⑦ 미리보기
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(350)
        pg.evaluate("document.getElementById('flPrevAdv').open = true")
        pg.wait_for_timeout(250)
        check("CTR 표시", pg.inner_text("#flCtr").endswith("%"))
        check("벤치마크 배지 CTR·잔존율", "벤치마크 시뮬레이션" in pg.inner_text("#flBenchCtr") and "벤치마크 시뮬레이션" in pg.inner_text("#flBenchRet"))
        check("툴팁 안내 문구", "추정치" in pg.inner_text("#flBenchTip") and "실제 유튜브 시청자 데이터가 아니며" in pg.inner_text("#flBenchTip"))
        check("실시간 미러 토글 보임", pg.is_visible("#flLocalMirror"))

        def triples():
            return pg.evaluate("""() => {
              const pick = root => Array.from(root.querySelectorAll('[data-flmetric]')).reduce((o,e)=>{o[e.getAttribute('data-flmetric')]=e.textContent;return o;},{});
              return { mirror: pick(document.querySelector('.fl-metrics')), whatif: pick(document.getElementById('flWhatIfNow')),
                       feed: pick(document.querySelector('#flFeed .fl-vid.mine')) };
            }""")
        pg.click('[data-flsw="cold"]')
        pg.wait_for_timeout(60)
        t1 = triples()
        check("스위치 끄면 3곳 CTR 동일", t1["mirror"].get("ctr") == t1["whatif"].get("ctr") == t1["feed"].get("ctr"), t1)
        check("스위치 끄면 3곳 잔존율 동일", t1["mirror"].get("ret") == t1["whatif"].get("ret") == t1["feed"].get("ret"), t1)
        check("스위치 끄면 3곳 등급 동일", t1["mirror"].get("grade") == t1["whatif"].get("grade") == t1["feed"].get("grade"), t1)
        pg.click('[data-flsw="cold"]')
        pg.wait_for_timeout(60)
        t2 = triples()
        check("다시 켜면 3곳 CTR 동일", t2["mirror"].get("ctr") == t2["whatif"].get("ctr") == t2["feed"].get("ctr"), t2)
        check("다시 켜면 숫자가 실제로 달라짐", t1["mirror"].get("ctr") != t2["mirror"].get("ctr"), (t1, t2))

        # 썸네일
        pg.click('[data-flsub="thumb"]')
        pg.wait_for_timeout(400)
        pg.evaluate("document.getElementById('flThumbAdv').open = true")
        pg.wait_for_timeout(200)
        check("썸네일 3안", pg.locator("#flThumbOpts .fl-vid").count() == 3)
        frames = pg.evaluate("""() => Array.from(document.querySelectorAll('#flThumbOpts .fl-thumb')).map(f => {
          const copy=f.querySelector('.fl-copy'), dur=f.querySelector('.dur'), badge=f.querySelector('.fl-badge');
          const cs=getComputedStyle(copy), ds=getComputedStyle(dur);
          const fr=f.getBoundingClientRect(), dr=dur.getBoundingClientRect();
          const r1=copy.querySelector('.fl-l1').getBoundingClientRect(), r2=copy.querySelector('.fl-l2').getBoundingClientRect();
          return { frame:[fr.width,fr.height,fr.top], text:[r1.top,r1.bottom,r2.top,r2.bottom], dur:[dr.top,dr.left,dr.width,dr.height],
             pad:[cs.paddingTop,cs.paddingRight,cs.paddingBottom,cs.paddingLeft], wb:cs.wordBreak, fs:parseFloat(cs.fontSize),
             z:ds.zIndex, right:ds.right, bottom:ds.bottom, badge: badge ? badge.textContent : null,
             l1: copy.querySelector('.fl-l1').textContent, l2: copy.querySelector('.fl-l2').textContent };
        })""")
        f0 = frames[0]
        check("옵션 썸네일 좌상단 배지 없음", all(x["badge"] is None for x in frames), [x["badge"] for x in frames])
        check("타임스탬프 우하단 8px·z-index 20", all(x["z"] == "20" and x["right"] == "8px" and x["bottom"] == "8px" for x in frames), [x["z"] for x in frames])
        ratios = [float(re.sub("px", "", p)) / f0["frame"][0] for p in f0["pad"]]
        check("카피 패딩 14/8/20/8%", all(abs(a - b) < 0.015 for a, b in zip(ratios, [0.14, 0.08, 0.20, 0.08])), ratios)
        check("카피 word-break keep-all", f0["wb"] == "keep-all", f0["wb"])
        check("카피 font-size 16~28px", 16 <= f0["fs"] <= 28, f0["fs"])
        check("타임스탬프가 카피와 겹치지 않음", all(x["dur"][0] >= x["text"][3] - 1 for x in frames), [(x["dur"][0], x["text"][3]) for x in frames])
        check("카피가 프레임 안에 있음", all(x["text"][0] >= 0 and x["text"][3] <= x["frame"][2] + x["frame"][1] + 1 for x in frames), frames[:1])
        check("포맷 태그는 카드 메타 칩", "60분 현장 실험" in pg.inner_text("#flThumbOpts .fl-vid .fl-meta-chips"))
        title_now = pg.input_value("#flTitle")
        split = pg.evaluate("() => { const c=document.querySelector('#flThumbOpts .fl-thumb .fl-copy'); return [c.querySelector('.fl-l1').textContent, c.querySelector('.fl-l2').textContent]; }")
        check("어절 보존 2줄", " ".join(split) == title_now.strip(), (split, title_now))

        # ⑦ 로컬 미러
        pg.click('[data-fltab="idea"]')
        pg.wait_for_timeout(250)
        before = pg.inner_text("#flFeed .fl-vid.mine .txt > b")
        api_calls = []
        pg.on("request", lambda r: api_calls.append(r.url) if "/api/" in r.url else None)
        pg.fill("#flTitle", "새벽 세 시 빨래방에서 60분 버티기")
        pg.wait_for_timeout(400)
        after_on = pg.inner_text("#flFeed .fl-vid.mine .txt > b")
        check("제목 수정 → 피드 즉시 반영", before != after_on and "새벽" in after_on, (before, after_on))
        check("그동안 서버 호출 0", not api_calls, api_calls[:3])
        pg.evaluate("document.getElementById('flLocalMirror').click()")
        pg.wait_for_timeout(150)
        check("토글 OFF 표시", pg.inner_text("#flLocalMirrorState") == "OFF", pg.inner_text("#flLocalMirrorState"))
        before_off = pg.inner_text("#flFeed .fl-vid.mine .txt > b")
        pg.fill("#flTitle", "미러가 꺼진 동안 쓴 다른 제목")
        pg.wait_for_timeout(350)
        check("OFF 중에는 피드가 따라오지 않음", pg.inner_text("#flFeed .fl-vid.mine .txt > b") == before_off)
        pg.evaluate("document.getElementById('flLocalMirror').click()")
        pg.wait_for_timeout(300)
        check("다시 ON이면 즉시 동기", "미러가 꺼진" in pg.inner_text("#flFeed .fl-vid.mine .txt > b"))

        # 피드 코너
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(250)
        feed = pg.evaluate("""() => {
          const v=document.querySelector('#flFeed .fl-vid.mine'), frame=v.querySelector('.fl-thumb');
          const b=frame.querySelector('.fl-badge'), c=frame.querySelector('.fl-copy'), d=frame.querySelector('.dur');
          const rb=b.getBoundingClientRect(), rd=d.getBoundingClientRect();
          const r1=c.querySelector('.fl-l1').getBoundingClientRect(), r2=c.querySelector('.fl-l2').getBoundingClientRect();
          const ov=(a,b)=>!(a.bottom<=b.top||b.bottom<=a.top||a.right<=b.left||b.right<=a.left);
          return { badge:b.textContent, badgeTop:rb.top, badgeBottom:rb.bottom, textTop:r1.top, textBottom:r2.bottom, durTop:rd.top,
                   overlapCB: ov(rb,r1), overlapCD: r2.bottom > rd.top + 1 };
        }""")
        check("피드 좌상단 '내 영상' 단독", feed["badge"] == "내 영상", feed)
        check("피드 카피·배지 겹침 없음", not feed["overlapCB"], feed)
        check("피드 카피·타임스탬프 겹침 없음", not feed["overlapCD"], feed)
        check("피드에 다른 배지 없음", pg.locator("#flFeed .fl-vid.mine .fl-badge").count() == 1)
        check("화면 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v39-desktop-flow.png"))
        b.close()


def mobile_checks(base):
    print("\n[5] 모바일 390px")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(800)
        open_flow(pg)
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        pg.click('[data-flmat="동네 24시 빨래방"]')
        pg.wait_for_timeout(150)
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1800)
        pg.click('[data-flpick="0"]')
        pg.wait_for_timeout(250)
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(250)
        pg.click('[data-flsub="thumb"]')
        pg.wait_for_timeout(350)
        pg.evaluate("document.getElementById('flPrevAdv').open = true")
        pg.wait_for_timeout(250)
        check("모바일 가로 넘침 0", pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1)
        check("모바일 썸네일 3안", pg.locator("#flThumbOpts .fl-vid").count() == 3)
        check("모바일 실시간 미러 토글 보임", pg.is_visible("#flLocalMirror"))
        boxes = pg.evaluate("""() => Array.from(document.querySelectorAll('#flThumbOpts .fl-thumb')).map(f => {
          const c=f.querySelector('.fl-copy'), d=f.querySelector('.dur').getBoundingClientRect();
          const r1=c.querySelector('.fl-l1').getBoundingClientRect(), r2=c.querySelector('.fl-l2').getBoundingClientRect();
          const fr=f.getBoundingClientRect();
          return [r1.top, r2.bottom, d.top, fr.top, fr.bottom];
        })""")
        check("모바일 카피·타임스탬프 겹침 없음", all(x[1] <= x[2] + 1 for x in boxes), boxes)
        check("모바일 카피가 프레임 안에 있음", all(x[0] >= x[3] - 1 and x[1] <= x[4] + 1 for x in boxes), boxes)
        check("모바일 오류 0", not errs, errs[:2])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v39-mobile-flow.png"))
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        worker_checks(base)
        boot_check(base)
        desktop_checks(base)
        mobile_checks(base)
    finally:
        httpd.shutdown()
    print("\n=========================")
    print("PASS %d / %d" % (len(passed), len(passed) + len(failed)))
    if failed:
        print("FAILED:")
        for n, d in failed[:20]:
            print(" -", n, str(d)[:180])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
