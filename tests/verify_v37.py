#!/usr/bin/env python3
"""
찌릿PD v3.7 검증 — 첫 화면 단순화 · 고급 도구 단계적 노출
① 정적: 버전 3.7 · 접힘(아코디언) 구조 · 첫 화면 핵심 흐름만 · 금칙어/오타 0
② 워커: /api/health 3.7 + progressive-disclosure + 기존 capability 유지
③ 데스크톱: 01 첫 화면(소재 입력 + 3안 뽑기만) → 3안 → 선택 카드 → 순서표(결과 전엔 계산기·곡선 숨김)
④ 02 씬 01부터 빈칸 0 · 03 대본 먼저(고급 접힘) · 04 체크리스트 먼저(내보내기 접힘)
⑤ 서버 AI가 01번 씬을 비워 보내도 내장 씬으로 채움
⑥ 모바일 390px: 단순화 화면 · 가로 넘침 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v37.py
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
    print("\n[1] 정적 — 버전·접힘 구조·문구")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 3.7", "version: '4.5.1'" in wrk)
    check("worker-api.js version 3.7", "version: '4.5.1'" in api)
    check("capability progressive-disclosure", "'progressive-disclosure'" in wrk and "'progressive-disclosure'" in api)
    check("기존 capability 유지", all(x in wrk for x in ["'four-step-flow'", "'genre-grammar'", "'angle-dedupe'"]))
    check("health 기존 네 단계 capability", "'four-step-flow'" in api)

    check("01 세부 설정 접힘", 'id="flIdeaAdv"' in idx and "세부 설정 열기" in idx and '<details class="fl-adv" id="flIdeaAdv">' in idx)
    check("01 핵심 흐름 순서", idx.index('id="flMaterial"') < idx.index('id="flIdeaBtn"') < idx.index('id="flIdeas"'))
    check("01 선택 카드", 'id="flPickedCard"' in idx and 'id="flTitle"' in idx and 'id="flMins"' in idx)
    check("01 첫 화면 꼬기·장르는 접힘 안", idx.index('id="flIdeaAdv"') < idx.index('id="flTwist"') and idx.index('id="flIdeaAdv"') < idx.index('id="flGenres"'))
    check("01 밈·클린가드 접힘 안", idx.index('id="flIdeaAdv"') < idx.index('id="flMemeCard"'))

    check("02 결과 전 빈 상태 카드", 'id="flCueEmpty"' in idx and 'id="flCueEmptyBtn"' in idx)
    check("02 결과 묶음", 'id="flCueResults"' in idx)

    check("03 하위 탭 4개", idx.count('data-flsub="') == 4, idx.count('data-flsub="'))
    check("03 기본 대본", 'data-flsub="script" aria-selected="true"' in idx)
    check("03 미러링은 고급 접힘", 'id="flPrevAdv"' in idx and 'data-flsub="mirror"' not in idx and 'data-flsubbody="mirror"' in idx)
    check("03 패킷 접힘", 'id="flPacketAdv"' in idx)
    check("03 썸네일 합성기 접힘", 'id="flThumbAdv"' in idx)

    check("04 내보내기 접힘", 'id="flShootAdv"' in idx and "비공개 메모 · 마스킹 내보내기" in idx)
    check("04 검수 먼저", idx.index('id="flChecks"') < idx.index('id="flShootAdv"'))
    check("04 저장 카드 먼저", idx.index('id="flSaveEp"') < idx.index('id="flShootAdv"'))

    panel = idx[idx.index('id="panel-flow"'):idx.index('<!-- ============ LEGAL FOOTER')]
    bad = [t for t in ["XSS", "PBKDF2", "AES-GCM", "Cloudflare D1", "localStorage", "Zero-Retention", "cs_"] if t in panel]
    check("작업실에 개발자 용어 0", not bad, bad)
    check("어미 중복 오타 0 (았/었+였)", re.search(r"[\uAC00-\uD7A3]{0,6}(?:았였|었였|였였)", idx) is None)

    for f in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
        p = os.path.join(ROOT, f)
        if not os.path.exists(p):
            continue
        body = open(p, encoding="utf-8").read()
        check(f + " 금칙어 0건", BAN_KO not in body and BAN_EN not in body.lower())
        check(f + " AIza 리터럴 0건", not re.search(r"AIza[0-9A-Za-z_-]{20,}", body))

    tsrc = open(os.path.abspath(__file__), encoding="utf-8").read()
    check("테스트 소스 금칙어 0건", BAN_KO not in tsrc and BAN_EN not in tsrc.lower())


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
    print("\n[2] 워커 /api/health")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto("%s/tests/sandbox.html" % base)
        h = pg.evaluate(WORKER_JS) or {}
        b.close()
    check("health version 3.7", h.get("version") == "4.5.1", h.get("version"))
    check("health capability progressive-disclosure", "progressive-disclosure" in (h.get("capabilities") or []), h.get("capabilities"))
    check("health 기존 capability 유지", all(x in (h.get("capabilities") or []) for x in ["four-step-flow", "genre-grammar", "angle-dedupe", "cloud-sync"]))


# ---------------------------------------------------------------- 데스크톱
MATERIAL = "동네 24시 빨래방"


def open_flow(pg):
    pg.click('.rail [data-nav="flow"]')
    pg.wait_for_timeout(350)


def desktop_checks(base):
    print("\n[3] 데스크톱 — 첫 화면 단순화 · 고급 도구 단계적 노출")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000},
                            permissions=["clipboard-read", "clipboard-write"],
                            accept_downloads=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:220]))
        pg.on("console", lambda m: errs.append("console:" + m.text[:180]) if m.type == "error" else None)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1300)
        open_flow(pg)
        pg.wait_for_timeout(250)

        print("\n  · 01 첫 화면")
        check("세부 설정 기본 접힘", pg.evaluate("document.getElementById('flIdeaAdv').open") is False)
        check("선택 카드 기본 숨김", pg.is_visible("#flPickedCard") is False)
        check("제목 입력칸도 숨김", pg.is_visible("#flTitle") is False)
        check("꼬기 슬라이더 숨김", pg.is_visible("#flTwist") is False)
        check("장르 칩 숨김", pg.is_visible("#flGenres") is False)
        check("밈 숨김", pg.is_visible("#flMemeCard") is False)
        visible_cta = pg.evaluate("""() => [...document.querySelectorAll('[data-flbody="idea"] .fl-cta')].filter(e => e.offsetParent !== null).length""")
        check("첫 화면 큰 버튼 1개", visible_cta == 1, visible_cta)
        start_inputs = pg.evaluate("""() => [...document.querySelectorAll('.fl-start input, .fl-start textarea, .fl-start select')].length""")
        check("첫 화면 카드 입력칸 1개", start_inputs == 1, start_inputs)
        check("소재 버튼 6개", pg.locator("#flMaterials .fl-chip").count() == 6)
        check("요약 줄에 접힘 안내", "꼬기 횟수" in pg.inner_text("#flIdeaAdv summary"), pg.inner_text("#flIdeaAdv summary"))

        print("\n  · 01 소재 → 3안 → 선택")
        pg.click('[data-flmat="%s"]' % MATERIAL)
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1600)
        check("3안 생성", pg.locator("#flIdeas .fl-idea").count() == 3)
        check("생성 뒤 선택 카드 표시", pg.is_visible("#flPickedCard"))
        check("제목 자동 입력", MATERIAL in pg.input_value("#flTitle"), pg.input_value("#flTitle"))
        check("길이 8칩 + 직접 입력", pg.locator("#flMins [data-flmin]").count() == 8 and pg.locator("#flMinCustom").count() == 1)
        check("안내 문구에 선택 안 반영", "안 1" in pg.inner_text("#flPickedSub"), pg.inner_text("#flPickedSub"))
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        pg.wait_for_timeout(200)
        check("세부 설정 열면 꼬기 보임", pg.is_visible("#flTwist"))
        check("세부 설정 열면 장르 보임", pg.is_visible("#flGenres"))
        check("설계도 7단계", pg.locator("#flSteps .fl-step").count() == 7, pg.locator("#flSteps .fl-step").count())
        check("설계도 제목에 소재", MATERIAL in pg.inner_text("#flStepTitle"))

        print("\n  · 02 결과 전에는 계산기·곡선 숨김")
        pg.click('[data-fltab="cue"]')
        pg.wait_for_timeout(300)
        check("빈 상태 카드 보임", pg.is_visible("#flCueEmpty"))
        check("계산기 숨김", pg.is_visible("#flCalcLen") is False)
        check("텐션 곡선 숨김", pg.is_visible("#flChart") is False)
        check("빈 상태 버튼", pg.is_visible("#flCueEmptyBtn"))
        pg.click("#flCueEmptyBtn")
        pg.wait_for_timeout(1700)
        check("결과 뒤 계산기 표시", pg.is_visible("#flCalcLen"))
        check("결과 뒤 곡선 표시", pg.is_visible("#flChart"))
        check("빈 상태 숨김", pg.is_visible("#flCueEmpty") is False)
        check("씬 10개", pg.locator("#flScenes .fl-scene").count() == 10)
        fields = pg.evaluate("""() => [...document.querySelectorAll('#flScenes .fl-scene')].map(el => {
          const ds = [...el.querySelectorAll('.meta > div')];
          const val = d => d.textContent.replace(d.querySelector('b').textContent, '').trim().replace(/[“”]/g, '');
          return ds.map(val).slice(0, 5);
        }).map(v => [v[0], v[1], v[2], v[4]].map(x => x.length))""")
        check("모든 씬 4칸 채움", all(min(f) > 3 for f in fields), fields[:2])
        first = pg.evaluate("""() => {
          const el = document.querySelector('#flScenes .fl-scene');
          const ds = [...el.querySelectorAll('.meta > div')];
          const val = d => d.textContent.replace(d.querySelector('b').textContent, '').trim().replace(/[“”]/g, '');
          return [el.querySelector('.top .lb').textContent.trim(), el.querySelector('.top .ttl').textContent.trim(), val(ds[0]), val(ds[1]), val(ds[2]), val(ds[4])];
        }""")
        check("01번 씬 제목 있음", bool(str(first[1]).strip()) and first[1] != "씬 1", first[1])
        check("01번 씬 화면·음향·자막·대사", all(str(first[i]).strip() for i in (2, 3, 4, 5)), first)
        check("01번 씬 구간 이름", first[0] == "콜드 오픈", first[0])

        print("\n  · 03 대본 먼저 · 고급 접힘")
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        check("대본 탭 기본 선택", pg.get_attribute('[data-flsub="script"]', "aria-selected") == "true")
        check("대본 보임", pg.is_visible("#flScript"))
        check("대본에 SCENE 1", "SCENE 1" in pg.inner_text("#flScript"))
        check("고급 지표 기본 접힘", pg.evaluate("document.getElementById('flPrevAdv').open") is False)
        check("CTR 숨김", pg.is_visible("#flCtr") is False)
        check("패킷 기본 접힘", pg.evaluate("document.getElementById('flPacketAdv').open") is False)
        check("AI 전달 패킷 숨김", pg.is_visible("#flPacket") is False)
        pg.click("#flPrevAdv summary")
        pg.wait_for_timeout(250)
        check("열면 CTR 보임", pg.is_visible("#flCtr") and pg.inner_text("#flCtr").endswith("%"))
        check("열면 미러링 피드", pg.locator("#flFeed .fl-vid").count() == 3)
        pg.click('[data-flsub="thumb"]')
        pg.wait_for_timeout(300)
        check("썸네일 3안", pg.locator("#flThumbOpts .fl-vid").count() == 3)
        check("합성기 기본 접힘", pg.evaluate("document.getElementById('flThumbAdv').open") is False)
        check("PNG 버튼 숨김", pg.is_visible("#flThumbDl") is False)
        pg.evaluate("document.getElementById('flThumbAdv').open = true")
        pg.wait_for_timeout(200)
        check("열면 PNG 버튼 보임", pg.is_visible("#flThumbDl"))

        print("\n  · 04 검수·저장 먼저 · 내보내기 접힘")
        pg.click('[data-fltab="shoot"]')
        pg.wait_for_timeout(350)
        check("체크리스트 6개", pg.locator("#flChecks .fl-check").count() == 6)
        check("저장 카드 보임", pg.is_visible("#flSaveEp"))
        check("내보내기 기본 접힘", pg.evaluate("document.getElementById('flShootAdv').open") is False)
        check("메모 숨김", pg.is_visible("#flMemo") is False)
        check("검수가 내보내기보다 위", pg.evaluate("document.getElementById('flChecks').getBoundingClientRect().top < document.getElementById('flShootAdv').getBoundingClientRect().top"))
        pg.evaluate("document.getElementById('flShootAdv').open = true")
        pg.wait_for_timeout(200)
        check("열면 메모 보임", pg.is_visible("#flMemo"))
        check("열면 내보내기 3버튼", all(pg.is_visible(s) for s in ["#flExpMd", "#flExpCsv", "#flExpPdf"]))

        check("오류 0", not errs, errs[:4])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v37-desktop.png"), full_page=False)
        ctx.close()
        b.close()


# ---------------------------------------------------------------- 서버 AI 경로
IDEA_JSON = {"text": "[" + ",".join([
    '{"tag":"관점 역전","why":"새 각도","title":"AI 제목 %d","note":"설명 %d","format":"NPC·시점 역전","device":"규칙 하나","hook":"훅 %d","target":"타겟 %d"}' % (i, i, i, i)
    for i in (1, 2, 3)]) + "]"}
# 일부러 01번 씬을 비우고 엉뚱한 구간 이름을 보낸다 — 앱이 내장 씬으로 채워야 한다
SCENE_JSON = {"text": "[" + ",".join([
    ('{"label":"버린 뻔한 기획 (클리셰 컷)","title":"","screen":"","sound":"","subtitle":"","line":"","risk":"","tension":9}' if i == 0 else
     '{"label":"%s","title":"AI 씬 %d","screen":"화면 %d","sound":"음향 %d","subtitle":"자막 %d","line":"대사 %d","risk":"변수 %d","tension":%d}'
     % (["콜드 오픈", "ACT 1 · 셋업", "ACT 1 · 탐색", "ACT 1 · 리셋 훅", "ACT 2 · 심화", "ACT 2 · 반전", "ACT 2 · 리셋 훅", "ACT 3 · 절정", "엔딩·회수", "엔딩·회수"][i], i + 1, i + 1, i + 1, i + 1, i + 1, i + 1, 5 + (i % 5)))
    for i in range(10)]) + "]"}


def ai_checks(base):
    print("\n[4] 서버 AI — 01번 씬이 비어 와도 채우는지")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))

        def route(route):
            req = route.request
            if req.method == "GET":
                route.fulfill(status=200, content_type="application/json", body='{"ok":true,"hasKey":true}')
                return
            body = json.loads(req.post_data or "{}")
            prompt = body.get("prompt", "")
            if "촬영 순서표" in prompt or "씬" in prompt:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(SCENE_JSON, ensure_ascii=False))
            else:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(IDEA_JSON, ensure_ascii=False))

        pg.route("**/api/generate", route)
        pg.goto(base + "/index.html?server=1", wait_until="load")
        pg.wait_for_timeout(1400)
        open_flow(pg)
        pg.click('[data-flmat="지하철 출근길"]')
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1500)
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1800)
        f0 = pg.evaluate("""() => {
          const el = document.querySelector('#flScenes .fl-scene');
          const ds = [...el.querySelectorAll('.meta > div')];
          const val = d => d.textContent.replace(d.querySelector('b').textContent, '').trim().replace(/[“”]/g, '');
          return [el.querySelector('.top .lb').textContent.trim(), el.querySelector('.top .ttl').textContent.trim(), val(ds[0]), val(ds[1]), val(ds[2]), val(ds[4])];
        }""")
        check("빈 01번 씬 제목 채움", bool(str(f0[1]).strip()) and f0[1] != "씬 1", f0[1])
        check("빈 01번 씬 화면 채움", len(str(f0[2]).strip()) > 3, f0[2])
        check("빈 01번 씬 음향 채움", len(str(f0[3]).strip()) > 3, f0[3])
        check("빈 01번 씬 자막 채움", len(str(f0[4]).strip()) > 3, f0[4])
        check("빈 01번 씬 대사 채움", len(str(f0[5]).strip()) >= 2, f0[5])
        check("01번 씬 구간 이름 교정", f0[0] == "콜드 오픈", f0[0])
        fields = pg.evaluate("""() => [...document.querySelectorAll('#flScenes .fl-scene')].map(el => {
          const ds = [...el.querySelectorAll('.meta > div')];
          const val = d => d.textContent.replace(d.querySelector('b').textContent, '').trim().replace(/[“”]/g, '');
          return ds.map(val).slice(0, 5);
        }).map(v => [v[0], v[1], v[2], v[4]].map(x => x.length))""")
        check("모든 씬 빈칸 0", all(min(x) >= 2 for x in fields), fields[:2])
        check("AI 씬 10 반영", "AI 씬 10" in pg.inner_text("#flScenes"))
        check("AI 경로 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v37-ai-scene01.png"), full_page=False)
        ctx.close()
        b.close()


# ---------------------------------------------------------------- 모바일
def mobile_checks(base):
    print("\n[5] 모바일 390px")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.on("console", lambda m: errs.append("console:" + m.text[:160]) if m.type == "error" else None)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1200)
        pg.click('.m-tabbar [data-nav="flow"]')
        pg.wait_for_timeout(450)
        check("모바일 작업실", pg.is_visible("#panel-flow"))
        check("세부 설정 접힘", pg.evaluate("document.getElementById('flIdeaAdv').open") is False)
        check("선택 카드 숨김", pg.is_visible("#flPickedCard") is False)
        ov = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("가로 넘침 없음", ov <= 1, ov)
        pg.click('[data-flmat="다이소 5천 원"]')
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1500)
        check("모바일 3안", pg.locator("#flIdeas .fl-idea").count() == 3)
        check("모바일 선택 카드", pg.is_visible("#flPickedCard"))
        pg.click('[data-fltab="cue"]')
        pg.wait_for_timeout(300)
        check("모바일 빈 순서표 안내", pg.is_visible("#flCueEmpty"))
        pg.click("#flCueEmptyBtn")
        pg.wait_for_timeout(1700)
        check("모바일 순서표", pg.locator("#flScenes .fl-scene").count() >= 6)
        ov2 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("순서표 넘침 없음", ov2 <= 1, ov2)
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        check("모바일 대본 먼저", pg.get_attribute('[data-flsub="script"]', "aria-selected") == "true")
        ov3 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("미리보기 넘침 없음", ov3 <= 1, ov3)
        check("모바일 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v37-mobile.png"), full_page=False)
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        worker_checks(base)
        desktop_checks(base)
        ai_checks(base)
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
