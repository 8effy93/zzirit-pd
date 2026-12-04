#!/usr/bin/env python3
"""
찌릿PD v3.7 검증 — 기획 작업실(4단계) 통합
① 정적: 버전 3.6 · 작업실 패널·네 단계 탭 · 금칙어 0 · 개발자 용어 0 · 어미 중복 오타 0 · 명칭 통일(시크릿 모드)
② 워커: /api/health 3.6 + four-step-flow + 기존 capability 유지
③ 데스크톱: 소재 선택 → 3안 → 순서표(계산기·텐션 곡선 클릭 이동) → 미리보기(지표·What-If·피드·썸네일 PNG·대본·쇼츠·패킷) → 저장(마스킹·체크리스트·시크릿)
④ 저장: 새로고침 뒤에도 유지 · 클라우드 payload 포함 · 기존 화면 회귀 없음
⑤ 모바일 390px: 가로 넘침 0 · 탭 전환 · 오류 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v36.py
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
    print("\n[1] 정적 — 버전·작업실 구조·문구")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 3.7", "version: '4.5.1'" in wrk)
    check("worker-api.js version 3.7", "version: '4.5.1'" in api)
    check("capability four-step-flow", "'four-step-flow'" in wrk and "'four-step-flow'" in api)
    check("기존 capability 유지", all(x in wrk for x in ["'genre-grammar'", "'angle-dedupe'", "'cloud-sync'", "'one-tap-flow'"]))

    check("작업실 패널", 'id="panel-flow"' in idx and 'data-panel="flow"' in idx)
    check("네 단계 탭", all(("data-fltab=\"%s\"" % k) in idx for k in ["idea", "cue", "preview", "shoot"]))
    check("탭 이름 4종", all(t in idx for t in ["아이디어 뽑기", "촬영 순서표", "미리보기·대본", "촬영 준비·저장"]))
    check("레일·드로어·하단탭·홈에 작업실", idx.count('data-nav="flow"') == 4, idx.count('data-nav="flow"'))
    check("TOOL_META flow", "flow:      { num: 'F'" in idx)

    check("친숙한 소재 5~10번 꼬기", "FL_TWIST_BANK" in idx and "5~10번 꼬기" in idx)
    check("해외 포맷 5종", "FL_FORMATS" in idx and idx.count("from: '해외") >= 5)
    check("장르 12종 연동", "GENRES.map(g =>" in idx and "data-flgenre" in idx)
    check("꼬기 단계 10종 라이브러리", "10단계" in idx and "key: 'meta'" in idx)

    check("촬영 시간·대본·컷 계산", "function flRenderCue(" in idx and "const cuts = Math.round(mins * 60 / 8)" in idx)
    check("텐션 곡선 클릭 이동", "data-flscene" in idx and "function flGoScene(" in idx)
    check("중간 리셋 훅 표시", "리셋 훅" in idx)

    check("What-If 스위치 4종", all(('data-flsw="%s"' % k) in idx for k in ["cold", "reset", "titleDup", "proof"]))
    check("유튜브 홈 피드 미러링", "실제 유튜브 홈 피드 미러링" in idx and "function flRenderFeed(" in idx)
    check("썸네일 1280x720 합성", 'width="1280" height="720"' in idx and "function flDownloadThumb(" in idx)
    check("장편 대본·쇼츠·패킷", all(x in idx for x in ["function flScriptText(", "function flShortsText(", "function flPacketText("]))

    check("마크다운·CSV·PDF 내보내기", all(x in idx for x in ["function flExportMd(", "function flExportCsv(", "function flPrint("]))
    check("비공개 메모 마스킹", "function flMaskText(" in idx and "비공개 메모 자동 마스킹" in idx)
    check("검수 체크리스트 6종", "FL_DEFAULT_CHECKS" in idx and idx.count("tag: '") >= 6)
    check("시크릿 모드 명칭 통일", "시크릿 모드" in idx and "격리 저장" not in idx)

    panel = idx[idx.index('id="panel-flow"'):idx.index('<!-- ============ LEGAL FOOTER')]
    bad = [t for t in ["XSS", "PBKDF2", "AES-GCM", "Cloudflare D1", "localStorage", "Zero-Retention", "cs_"] if t in panel]
    check("작업실에 개발자 용어 0", not bad, bad)
    check("작업실에 홍보·과장 문구 0", not re.search(r"대박|역대급|압도적|최고의|혁명", re.sub(r'placeholder="[^"]*"', "", panel)))

    check("어미 중복 오타 0 (았/었+였)", re.search(r"[\uAC00-\uD7A3]{0,6}(?:았였|었였|였였)", idx) is None)
    check("깨진 조사 오타 0 (였였·였습니다 중복)", "였였" not in idx and "았였" not in idx and "었였" not in idx)

    check("flow 저장 키", "const FL_STORE = 'zziritpd.flow.v1'" in idx)
    check("save/load 에 flow 포함", "flow: flPersist()," in idx and "if (o.flow) flApply(o.flow);" in idx)
    check("백업 payload 에 flow", "flow: flPersist(),\n    projects:" in idx)
    check("클라우드 병합에 flow", "flow: (() => {" in idx)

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
    check("health version 3.6", h.get("version") == "4.5.1", h.get("version"))
    check("health capability four-step-flow", "four-step-flow" in (h.get("capabilities") or []), h.get("capabilities"))
    check("health 기존 capability 유지", all(x in (h.get("capabilities") or []) for x in ["genre-grammar", "angle-dedupe", "cloud-sync"]))


# ---------------------------------------------------------------- 데스크톱
MATERIAL = "동네 24시 빨래방"


def open_flow(pg):
    pg.click('.rail [data-nav="flow"]')
    pg.wait_for_timeout(350)


def desktop_checks(base):
    print("\n[3] 데스크톱 — 소재 → 3안 → 순서표 → 미리보기 → 저장")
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
        check("첫 화면 오류 0", not errs, errs[:3])

        open_flow(pg)
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        check("작업실 열림", pg.is_visible("#panel-flow"))
        check("작업실 제목", pg.inner_text("#crumbName") == "기획 작업실", pg.inner_text("#crumbName"))
        check("01 탭 기본 선택", pg.get_attribute('[data-fltab="idea"]', "aria-selected") == "true")
        check("가이드 기본 ON", pg.get_attribute("#flGuideBtn", "aria-pressed") == "true")
        check("시크릿 기본 OFF", "시크릿" in pg.inner_text("#flSecretBtn") and "ON" not in pg.inner_text("#flSecretBtn"))
        check("시작 상태: 3안 없음 안내", "아직 기획이 없습니다" in pg.inner_text("#flIdeas"))

        # 소재 + 꼬기
        pg.click('[data-flmat="%s"]' % MATERIAL)
        pg.wait_for_timeout(180)
        check("소재가 입력칸에 들어감", pg.input_value("#flMaterial") == MATERIAL, pg.input_value("#flMaterial"))
        check("꼬기 기본 7단계", pg.locator("#flSteps .fl-step").count() == 7)
        check("설계도 제목에 소재", MATERIAL in pg.inner_text("#flStepTitle"))
        pg.eval_on_selector("#flTwist", "e => { e.value = 9; e.dispatchEvent(new Event('input', {bubbles:true})); }")
        pg.wait_for_timeout(200)
        check("꼬기 9단계 반영", pg.locator("#flSteps .fl-step").count() == 9)
        check("남들과 안 겹치는 정도 계산", pg.inner_text("#flDedupe").endswith("점"), pg.inner_text("#flDedupe"))

        # 3안
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1600)
        check("기획 3안 생성", pg.locator("#flIdeas .fl-idea").count() == 3)
        check("3안 제목에 소재", MATERIAL in pg.inner_text("#flIdeas"))
        check("선택 시 제목 자동 채움", MATERIAL in pg.input_value("#flTitle"), pg.input_value("#flTitle"))
        check("첫 3초 훅 자동", len(pg.input_value("#flHook")) > 5, pg.input_value("#flHook"))

        # 길이
        pg.click('[data-flmin="60"]')
        pg.wait_for_timeout(200)
        check("60분 선택", "60" in pg.inner_text("#flCalcLen"), pg.inner_text("#flCalcLen"))

        # 순서표
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1800)
        check("02 탭으로 이동", pg.get_attribute('[data-fltab="cue"]', "aria-selected") == "true")
        n_scenes = pg.locator("#flScenes .fl-scene").count()
        check("씬 10개 생성", n_scenes == 10, n_scenes)
        check("예상 촬영 시간 계산", "2.8" in pg.inner_text("#flCalcRec"), pg.inner_text("#flCalcRec"))
        check("대본 분량 계산", "21,000" in pg.inner_text("#flCalcChars"), pg.inner_text("#flCalcChars"))
        check("컷 수 계산", "450" in pg.inner_text("#flCalcCuts"), pg.inner_text("#flCalcCuts"))
        check("텐션 곡선 점 10개", pg.locator("#flChart .pt").count() == 10)
        check("씬별 화면·음향·자막·대사", all(k in pg.inner_text("#flScenes .fl-scene") for k in ["화면", "음향", "자막", "대사"]))
        check("중간 리셋 훅 씬 존재", "리셋 훅" in pg.inner_text("#flScenes"))
        pg.locator("#flChart .pt").nth(4).locator("circle").click()
        pg.wait_for_timeout(400)
        check("곡선 점 클릭 → 씬 강조", pg.locator("#flScenes .fl-scene.focus").count() == 1)

        # 다른 길이 → 씬 수 변화 (길이 칩은 01 탭에 있음)
        pg.click('[data-fltab="idea"]')
        pg.wait_for_timeout(250)
        pg.click('[data-flmin="12"]')
        pg.wait_for_timeout(250)
        pg.click('[data-fltab="cue"]')
        pg.wait_for_timeout(200)
        pg.click("#flRegenCue")
        pg.wait_for_timeout(1600)
        check("12분이면 8씬", pg.locator("#flScenes .fl-scene").count() == 8, pg.locator("#flScenes .fl-scene").count())
        pg.click('[data-fltab="idea"]')
        pg.wait_for_timeout(200)
        pg.click('[data-flmin="60"]')
        pg.wait_for_timeout(200)
        pg.click('[data-fltab="cue"]')
        pg.wait_for_timeout(200)
        pg.click("#flRegenCue")
        pg.wait_for_timeout(1600)

        # 미리보기
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        pg.evaluate("document.getElementById('flPrevAdv').open = true")
        check("CTR 표시", pg.inner_text("#flCtr").endswith("%"), pg.inner_text("#flCtr"))
        check("30초 잔존율", pg.inner_text("#flRet").endswith("%"))
        check("AVD", pg.inner_text("#flAvd").endswith("%"))
        check("알고리즘 등급", pg.inner_text("#flGrade") in list("SABC"), pg.inner_text("#flGrade"))
        base_ctr = pg.inner_text("#flCtr")
        pg.click('[data-flsw="cold"]')
        pg.wait_for_timeout(300)
        check("What-If 끄면 CTR 낮아짐", pg.inner_text("#flCtr") != base_ctr, (base_ctr, pg.inner_text("#flCtr")))
        pg.click('[data-flsw="cold"]')
        pg.wait_for_timeout(250)
        check("피드 3개", pg.locator("#flFeed .fl-vid").count() == 3)
        check("내 영상 강조", pg.locator("#flFeed .fl-vid.mine").count() == 1)
        check("잔존율 곡선", pg.locator("#flRetChart svg").count() == 1)

        pg.click('[data-flsub="talk"]')
        pg.wait_for_timeout(250)
        check("시사회 악플·호평 6개", pg.locator("#flTalk .fl-scene").count() == 6)
        pg.click('[data-fltalk="bad"]')
        pg.wait_for_timeout(200)
        check("악플만 보기 3개", pg.locator("#flTalk .fl-scene").count() == 3)
        pg.click('[data-fltalk="all"]')

        pg.click('[data-flsub="thumb"]')
        pg.wait_for_timeout(400)
        pg.evaluate("document.getElementById('flThumbAdv').open = true")
        check("썸네일 3안", pg.locator("#flThumbOpts .fl-vid").count() == 3)
        check("썸네일 캔버스", pg.locator("#flThumbCanvas").count() == 1)
        dim = pg.evaluate("() => { const c = document.getElementById('flThumbCanvas'); return [c.width, c.height]; }")
        check("합성 캔버스 1280×720", dim == [1280, 720], dim)
        with pg.expect_download() as dl:
            pg.click("#flThumbDl")
        d = dl.value
        check("PNG 다운로드", d.suggested_filename.endswith(".png"), d.suggested_filename)
        pg.click('[data-flthumb="B"]')
        pg.wait_for_timeout(250)
        check("B안 채택 반영", pg.locator("#flThumbOpts .fl-vid.mine").count() == 1)

        pg.click('[data-flsub="script"]')
        pg.wait_for_timeout(300)
        sc = pg.inner_text("#flScript")
        check("대본에 SCENE 1", "SCENE 1" in sc and "SCENE 10" in sc, sc[:120])
        check("대본에 화면·음향·자막·대사", all(k in sc for k in ["- 화면:", "- 음향:", "- 자막:", "- 대사:"]))
        check("대본 오타 0", not re.search(r"(?:았였|었였|였였)", sc))

        pg.click('[data-flsub="shorts"]')
        pg.wait_for_timeout(250)
        check("쇼츠 4비트", pg.locator("#flShorts .fl-beat").count() == 4)
        check("쇼츠 45초", "0:35–0:45" in pg.inner_text("#flShorts"))

        pg.evaluate("document.getElementById('flPacketAdv').open = true")
        pg.wait_for_timeout(250)
        check("패킷에 제목·씬", "찌릿PD 기획 패킷" in pg.inner_text("#flPacket") and "씬 구성" in pg.inner_text("#flPacket"))

        # 04 저장
        pg.click('[data-fltab="shoot"]')
        pg.wait_for_timeout(350)
        check("체크리스트 6개", pg.locator("#flChecks .fl-check").count() == 6)
        pg.check('[data-flcheck="0"]')
        pg.wait_for_timeout(200)
        check("체크 진행률", pg.inner_text("#flCheckDone") == "1", pg.inner_text("#flCheckDone"))
        check("돌발 변수 3개", pg.locator("#flVars .fl-var").count() == 3)

        pg.evaluate("document.getElementById('flShootAdv').open = true")
        pg.wait_for_timeout(150)
        pg.fill("#flMemo", "엠바고 12/10 22시 / 협찬 단가 300만 원 / 담당 010-1234-5678")
        pg.wait_for_timeout(200)
        pg.click("#flExpMd")
        pg.wait_for_timeout(500)
        clip = pg.evaluate("() => navigator.clipboard.readText()")
        check("마크다운 복사", "## 촬영 순서표" in clip and "SCENE 1" in clip, clip[:80])
        check("비공개 메모 원문 미포함", "010-1234-5678" not in clip and "300만 원" not in clip)
        check("민감정보 마스킹 표시", "▮▮▮" in clip, clip[-200:])
        with pg.expect_download() as dl2:
            pg.click("#flExpCsv")
        check("CSV 다운로드", dl2.value.suggested_filename.endswith(".csv"), dl2.value.suggested_filename)

        # 저장 유지
        pg.reload()
        pg.wait_for_timeout(1200)
        open_flow(pg)
        check("새로고침 뒤 제목 유지", MATERIAL in pg.input_value("#flTitle"), pg.input_value("#flTitle"))
        check("새로고침 뒤 3안 유지", pg.locator("#flIdeas .fl-idea").count() == 3)
        check("새로고침 뒤 체크 유지", pg.evaluate("document.querySelector('[data-flcheck=\"0\"]').checked") is True)

        # 시크릿
        pg.click("#flSecretBtn")
        pg.wait_for_timeout(250)
        check("시크릿 표시", "시크릿" in pg.inner_text("#flStateTxt"), pg.inner_text("#flStateTxt"))
        check("시크릿이면 로컬 저장 안 함", pg.evaluate("localStorage.getItem('zziritpd.flow.v1')") is None)
        pg.click("#flSecretBtn")
        pg.wait_for_timeout(300)
        check("시크릿 끄면 다시 저장", pg.evaluate("!!localStorage.getItem('zziritpd.flow.v1')") is True)

        # 클라우드 payload
        payload_ok = pg.evaluate("""() => {
          try {
            const o = JSON.parse(localStorage.getItem('pdstudio.v1') || '{}');
            return !!(o.flow && o.flow.scenes && o.flow.scenes.length);
          } catch(e){ return false; }
        }""")
        check("작업실 기록이 작업실 저장에 포함", payload_ok)

        # 기존 화면 회귀
        pg.click('.rail [data-nav="home"]')
        pg.wait_for_timeout(350)
        check("홈 화면 정상", pg.is_visible("#panel-home") and not pg.is_visible("#panel-ideas"))
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(300)
        check("기획 화면 3선", pg.is_visible("#panel-ideas") and pg.locator("#ideaGrid .idea-card").count() == 3)
        pg.click('.rail [data-nav="script"]')
        pg.wait_for_timeout(300)
        check("기존 런다운 화면 정상", pg.is_visible("#panel-script"))
        check("오류 0", not errs, errs[:4])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v36-desktop.png"), full_page=False)
        ctx.close()
        b.close()



# ---------------------------------------------------------------- 서버 AI 경로
IDEA_JSON = {"text": "[" + ",".join([
    '{"tag":"관점 역전","why":"새 각도","title":"AI 제목 %d","note":"설명 %d","format":"NPC·시점 역전","device":"규칙 하나","hook":"훅 %d","target":"타겟 %d"}' % (i, i, i, i)
    for i in (1, 2, 3)]) + "]"}
SCENE_JSON = {"text": "[" + ",".join([
    '{"t":"%d:%02d-%d:%02d","label":"%s","title":"AI 씬 %d","screen":"화면 %d","sound":"음향 %d","subtitle":"자막 %d","line":"대사 %d","risk":"변수 %d","tension":%d}'
    % (i * 6, 0, (i + 1) * 6, 0, ["콜드 오픈", "ACT 1 · 셋업", "ACT 1 · 탐색", "ACT 1 · 리셋 훅", "ACT 2 · 심화", "ACT 2 · 반전", "ACT 2 · 리셋 훅", "ACT 3 · 절정", "엔딩·회수", "엔딩·회수"][i], i + 1, i + 1, i + 1, i + 1, i + 1, i + 1, 5 + (i % 5))
    for i in range(10)]) + "]"}


def ai_checks(base):
    print("\n[5] 서버 AI 경로 — 응답 JSON 파싱과 반영")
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
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        pg.click('[data-flmat="지하철 출근길"]')
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1500)
        ideas = pg.inner_text("#flIdeas")
        check("서버 AI 3안 반영", "AI 제목 1" in ideas and "AI 제목 2" in ideas and "AI 제목 3" in ideas, ideas[:120])
        check("AI 결과 안내 문구", "AI가 만든 3안" in pg.inner_text("#flIdeaNote"), pg.inner_text("#flIdeaNote"))
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1700)
        scenes = pg.inner_text("#flScenes")
        check("서버 AI 순서표 반영", "AI 씬 1" in scenes and "AI 씬 10" in scenes, scenes[:120])
        check("AI 씬 시간 반영", "0:00" in scenes and "1:00:00" in scenes, scenes[:80])
        tcs = pg.eval_on_selector_all("#flScenes .fl-scene .tc", "els => els.map(e => e.textContent)")
        def sec(v):
            p = [int(x) for x in v.split(":")]
            return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1]
        spans = [x.split("–") for x in tcs]
        ok = len(spans) == 10
        prev = 0
        for a0, b0 in spans:
            if sec(b0) <= sec(a0) or sec(a0) != prev:
                ok = False
            prev = sec(b0)
        check("AI 씬 시간이 겹치지 않고 이어짐", ok, tcs)
        check("AI 씬 마지막이 60분", sec(spans[-1][1]) == 3600, spans[-1])
        check("AI 경로 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v36-ai.png"), full_page=False)
        ctx.close()
        b.close()

# ---------------------------------------------------------------- 모바일
def mobile_checks(base):
    print("\n[4] 모바일 390px")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.on("console", lambda m: errs.append("console:" + m.text[:160]) if m.type == "error" else None)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1200)
        check("하단 탭에 작업실", pg.locator('.m-tabbar [data-nav="flow"]').count() == 1)
        pg.click('.m-tabbar [data-nav="flow"]')
        pg.wait_for_timeout(450)
        check("모바일 작업실 열림", pg.is_visible("#panel-flow"))
        pg.evaluate("document.getElementById('flIdeaAdv').open = true")
        ov = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("가로 넘침 없음", ov <= 1, ov)
        pg.click('[data-flmat="다이소 5천 원"]')
        pg.click("#flIdeaBtn")
        pg.wait_for_timeout(1500)
        check("모바일 3안", pg.locator("#flIdeas .fl-idea").count() == 3)
        pg.click("#flCueBtn")
        pg.wait_for_timeout(1700)
        check("모바일 순서표", pg.locator("#flScenes .fl-scene").count() >= 6)
        ov2 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("순서표에서도 넘침 없음", ov2 <= 1, ov2)
        pg.click('[data-fltab="preview"]')
        pg.wait_for_timeout(400)
        ov3 = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("미리보기에서도 넘침 없음", ov3 <= 1, ov3)
        check("모바일 오류 0", not errs, errs[:3])
        pg.screenshot(path=os.path.join(SHOT_DIR, "verify-v36-mobile.png"), full_page=False)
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
