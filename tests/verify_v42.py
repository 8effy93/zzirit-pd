#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.2 검증 — 찌릿PD 2.0 리뉴얼
A. 4탭 IA (스튜디오 · 에피소드 작업실 · AI 기획 도구함 · 내 채널 메모리) + 모바일 4탭
B. 스튜디오 투트랙(주제 한 줄 · 도구 미리보기) · 첫 방문 빈 화면 탈출
C. 에피소드 작업실 4단계 스텝 바 · 폼 다이어트 · 용어 1줄 번역 · 다음 행동 연결
D. 내 채널 메모리 문구 정리 · 스튜디오 지표 접기 · PD 메모 토스트 · 24시간 캐시
E. 보존: 12장르·3중 중복 차단·ACT 엔진·서버 AI·미러·D1·AES-GCM·도구 10종

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v42.py
"""
import functools
import http.server
import json
import os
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
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(QuietHandler, directory=ROOT))
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


VIDEOS = [
    {"title": "월 20만 원으로 한 달 먹기", "views": 120000, "likes": 3200, "comments": 240, "duration": 640,
     "published": "2026-11-01T00:00:00Z", "id": "v1"},
    {"title": "3년 쓴 에어프라이어, 지금 버리세요", "views": 84000, "likes": 2100, "comments": 130, "duration": 590,
     "published": "2026-11-08T00:00:00Z", "id": "v2"},
    {"title": "자취방 100만 원 리셋", "views": 40000, "likes": 900, "comments": 60, "duration": 700,
     "published": "2026-11-15T00:00:00Z", "id": "v3"},
    {"title": "다이소 5천 원 주방템", "views": 20000, "likes": 500, "comments": 40, "duration": 420,
     "published": "2026-11-20T00:00:00Z", "id": "v4"},
]
CHANNEL = {"id": "UCcache", "title": "캐시테스트 채널", "handle": "@cachetest", "subs": 12000}


def static_checks():
    print("\n[1] 정적 — 버전 · 4탭 · 문구 · 보존 항목")
    idx = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    wrk = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
    api = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
    sw = open(os.path.join(ROOT, "sw.js"), encoding="utf-8").read()

    check("APP_VERSION v4.3", "const APP_VERSION = 'v4.5.1'" in idx)
    check("푸터 v4.3", 'class="foot-ver">v4.5.1 · PWA' in idx)
    check("sw.js zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in sw)
    check("_worker.js version 4.2", "version: '4.5.1'" in wrk)
    check("worker-api.js version 4.2", "version: '4.5.1'" in api)
    check("신규 capability 5종",
          all(("'%s'" % c) in wrk for c in ["four-tab-ia", "workspace-steps", "yt-cache-24h", "empty-state-escape", "form-diet"]))

    # 4탭
    for tab, label in (("studio", "스튜디오"), ("workspace", "에피소드 작업실"),
                       ("toolbox", "AI 기획 도구함"), ("memory", "내 채널 메모리")):
        check("PC 4탭 — " + label, ('data-tab="%s"' % tab) in idx and label in idx)
    bar = idx[idx.index('<nav class="m-tabbar"'):]
    bar = bar[:bar.index("</nav>")]
    check("모바일 하단 4탭", bar.count("<button") == 4 and all(('data-tab="%s"' % t) in bar
                                                        for t in ("studio", "workspace", "toolbox", "memory")))

    # 대외 문구
    check("YOUTUBE_API_KEY 화면 0건", "YOUTUBE_API_KEY" not in idx)
    check("피클/pickle 0건", "피클" not in idx and "pickle" not in idx.lower())
    check("개발자 문구 0건", "YOUTUBE_API_KEY" not in idx and "배포된 서버에서만" not in idx)

    # 스튜디오 카피
    check("히어로 — 주제 한 줄이면", "주제 한 줄이면" in idx and "촬영 가능한 런다운" in idx)
    check("히어로 서브카피", "언제 무엇이 보일지" in idx)
    check("주제 입력 → 런다운 바로 짜기", 'id="homeQuickTopic"' in idx and "런다운 바로 짜기" in idx)
    check("퀵 액션 3종", all(x in idx for x in ["오늘의 아이디어 3선 뽑기", "댓글에서 빈틈 주제 찾기", "지금 뜨는 48시간 트렌드"]))
    check("채널 연결 슬림 배너", "최근 15개 영상의 떡상 공식을 기억해" in idx and "샘플 채널로 10초 체험" in idx)
    check("도구함 미리보기 3탭", all(x in idx for x in ["소재 찾기", "촬영·쇼츠", "검증·복기"]))
    check("빈 화면 탈출 버튼", "10초 만에 샘플 기획안 구경하기" in idx)

    # 용어 · 폼
    check("용어 1줄 번역 4종", all(x in idx for x in ["로그라인</b> 한 줄 요약", "이탈 막는 첫 시선 고정",
                                                     "던짐 → 비틂 → 회수 구조", "구간별 화면·자막·음향·대사표"]))
    check("폼 다이어트 — 세부 옵션", 'id="scAdv"' in idx and "+ 세부 옵션 열기" in idx)
    check("런다운 다음 행동 — 시사회·썸네일", "가상 시청자 시사회 돌리기 (자동 입력)" in idx and "썸네일 배틀룸으로 넘기기" in idx)

    # 보존
    check("보존 — 12장르", idx.count('data-idea-field="') == 12)
    check("보존 — 3중 중복 차단", "recent_angles" in wrk and "0.35" in wrk and "creatorSeed" in idx)
    check("보존 — ACT 2단계 엔진", "flEnsureActs" in idx and "flRenderCharProgress" in idx and "long-form-act" in wrk)
    check("보존 — 03 서버 AI", "/api/studio/package" in idx and "/api/studio/diagnose" in idx)
    check("보존 — 실시간 미러 3뷰", "실시간 미러" in idx and "모바일 피드 (390px)" in idx and "쇼츠 9:16" in idx)
    check("보존 — D1 · AES-GCM · .zzirit", "cloudMerge" in idx and "AES-GCM" in idx and ".zzirit" in idx)
    check("보존 — 10개 도구", idx.count('class="nav-item" data-nav="') >= 20 and "TOOL_KEYS10" in idx)


def desktop_checks(base):
    print("\n[2] 데스크톱 1440 — 4탭 · 스튜디오 · 작업실 스텝 · 도구함 그룹")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR")
        pg = ctx.new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text[:200]) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1500)

        vis = lambda: pg.evaluate("() => [...document.querySelectorAll('[data-panel]')].filter(p => p.offsetParent !== null).map(p => p.id)")
        check("첫 화면은 스튜디오 홈 하나", vis() == ["panel-home"], vis())
        check("4탭 표시 · 스튜디오 선택", pg.evaluate("() => document.querySelector('.ztab[data-tab=studio]').getAttribute('aria-selected')") == "true")
        check("스튜디오 상태바", pg.is_visible("#studioCloudBtn") and pg.is_visible("[data-open-palette]"))
        pg.click("[data-open-palette]")
        pg.wait_for_timeout(300)
        check("⌘K 빠른 검색 열림", pg.is_visible("#paletteBack"))
        pg.keyboard.press("Escape")
        pg.wait_for_timeout(200)

        # 빈 화면 탈출
        check("첫 방문 0건 카운터 숨김", not pg.is_visible("#deskCard .dk-grid") and pg.is_visible("#homeSampleBtn"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-studio.png"), full_page=False)
        pg.click("#homeSampleBtn")
        pg.wait_for_timeout(600)
        check("샘플 기획안 → 기획 화면", vis() == ["panel-ideas"], vis())
        check("샘플 3선 카드", pg.locator("#ideaGrid .idea-card").count() == 3)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-ideas.png"), full_page=False)

        # 스튜디오 도구 미리보기 탭
        pg.click('.ztab[data-tab="studio"]')
        pg.wait_for_timeout(400)
        check("홈 도구 미리보기 4장(소재)", pg.locator("#homeToolGrid .ht-card").count() == 4)
        pg.click('#panel-home [data-ht-group="shoot"]')
        pg.wait_for_timeout(250)
        check("미리보기 촬영·쇼츠 3장", pg.locator("#homeToolGrid .ht-card").count() == 3)
        check("미리보기 탭 선택 표시", pg.get_attribute('#panel-home [data-ht-group="shoot"]', "aria-selected") == "true")

        # 작업실 4단계
        pg.click('.ztab[data-tab="workspace"]')
        pg.wait_for_timeout(500)
        check("작업실 → 스튜디오 아님", pg.evaluate("() => document.body.dataset.tab") == "workspace")
        labels = pg.eval_on_selector_all("#panel-flow .ws-step b", "els => els.map(e => e.textContent)")
        check("4단계 이름", labels == ["소재·기획", "런다운(큐시트)", "업로드 전 점검", "업로드 후 복기"], labels)
        check("1단계 선택", pg.get_attribute('#panel-flow .ws-step[data-ws-view="flow"]', "aria-current") == "true")
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-workspace.png"), full_page=False)
        pg.click('#panel-flow .ws-step[data-ws-view="script"]')
        pg.wait_for_timeout(500)
        check("2단계 → 런다운 화면", vis() == ["panel-script"], vis())
        check("폼 다이어트 — 기본은 주제·길이", pg.is_visible("#sc-topic") and pg.is_visible("#sc-len") and not pg.is_visible("#sc-title"))
        check("세부 옵션 열기 존재", pg.is_visible("#scAdv summary"))
        check("용어 번역 스트립", "한 줄 요약" in pg.inner_text("#panel-script .term-gloss"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-script.png"), full_page=False)
        pg.click('#panel-script .ws-step[data-ws-view="screening"]')
        pg.wait_for_timeout(500)
        check("3단계 → 시사회", vis() == ["panel-screening"], vis())
        check("3단계 하위 시사회·썸네일", pg.is_visible("#panel-screening .ws-sub")
              and pg.get_attribute('#panel-screening .ws-sub [data-ws-view="screening"]', "aria-selected") == "true")
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-step3.png"), full_page=False)
        pg.click('#panel-screening .ws-sub [data-ws-view="thumbnail"]')
        pg.wait_for_timeout(500)
        check("3단계 썸네일로 이동", vis() == ["panel-thumbnail"], vis())
        check("썸네일에서도 3단계 유지", pg.get_attribute('#panel-thumbnail .ws-step[data-ws-view="screening"]', "aria-current") == "true")

        # 도구함 그룹
        pg.click('.ztab[data-tab="toolbox"]')
        pg.wait_for_timeout(500)
        check("도구함 10개 카드", pg.locator("#toolGrid .tool-card").count() == 10)
        check("도구함 탭에서는 작업실 스텝 숨김", pg.evaluate("() => [...document.querySelectorAll('.ws-steps')].filter(e => getComputedStyle(e).display !== 'none').length") == 0)
        pg.click('#toolGroups [data-tool-group="verify"]')
        pg.wait_for_timeout(250)
        shown = pg.evaluate("() => [...document.querySelectorAll('#toolGrid .tool-card')].filter(c => !c.hidden).map(c => c.getAttribute('data-nav'))")
        check("검증·성과 그룹 3개", shown == ["screening", "thumbnail", "autopsy"], shown)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-toolbox.png"), full_page=False)
        pg.click('#toolGroups [data-tool-group="all"]')
        pg.wait_for_timeout(250)
        check("전체 10개 복귀", pg.evaluate("() => [...document.querySelectorAll('#toolGrid .tool-card')].filter(c => !c.hidden).length") == 10)

        # 메모리
        pg.click('.ztab[data-tab="memory"]')
        pg.wait_for_timeout(600)
        check("메모리 → 채널 화면", vis() == ["panel-channel"], vis())
        check("채널 연결 문구(개발자 용어 없음)", "채널 핸들(@채널명)이나 URL" in pg.inner_text("#panel-channel")
              and "YOUTUBE_API_KEY" not in pg.inner_text("#panel-channel"))
        check("스튜디오 지표 기본 접힘", not pg.is_visible("#st-ctr"))
        pg.click("#studioAdv summary")
        pg.wait_for_timeout(250)
        check("정밀도 2배 토글 열림", pg.is_visible("#st-ctr"))
        check("프로필 줄", pg.is_visible(".mem-profile"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-memory.png"), full_page=False)

        # PD 메모 토스트
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(500)
        pg.click("#ideaGrid .idea-card .ic-reject")
        pg.wait_for_timeout(400)
        check("별로 → PD 메모 토스트", "PD 메모에 기록됨" in pg.inner_text("#toastWrap"), pg.inner_text("#toastWrap")[:150])

        # 설정 > 데이터 백업
        pg.click("#settingsBtn")
        pg.wait_for_timeout(350)
        check("설정 제목", pg.inner_text("#settingsTitle") == "설정")
        check("설정 안에 데이터 백업", pg.locator("#settingsBackup #workroom").count() == 1)
        check("암호화 백업 버튼 노출", pg.is_visible("#wrEncrypt"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-settings.png"), full_page=False)
        pg.click("#closeSettings")
        pg.wait_for_timeout(250)

        check("데스크톱 콘솔 오류 0", not errs, errs[:4])
        ctx.close()
        b.close()


def cache_checks(base):
    print("\n[3] 내 채널 메모리 — 24시간 캐시 · 메모리 갱신")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1280, "height": 900}, locale="ko-KR")
        pg = ctx.new_page()
        calls = {"channel": 0}

        def route(r):
            u = r.request.url
            if "/api/channel" in u:
                calls["channel"] += 1
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "channel": CHANNEL, "videos": VIDEOS,
                                                  "stats": {"subs": 12000}}, ensure_ascii=False))
            if "/api/generate" in u:
                return r.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "hasKey": False, "text": "[]"}))
            return r.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))

        pg.route("**/api/**", route)
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1200)
        pg.click('.ztab[data-tab="memory"]')
        pg.wait_for_timeout(500)
        pg.fill("#brainInput", "@cachetest")
        pg.click("#brainConnect")
        pg.wait_for_timeout(1400)
        check("채널 연결 1회 호출", calls["channel"] == 1, calls)
        check("기억 완료 표시", "기억" in pg.inner_text("#brainStatus"))
        pg.click("#brainConnect")
        pg.wait_for_timeout(1000)
        check("같은 채널 재연결은 캐시(추가 호출 0)", calls["channel"] == 1, calls)
        pg.click("[data-brain-refresh]")
        pg.wait_for_timeout(1400)
        check("메모리 갱신은 실제 재호출", calls["channel"] == 2, calls)
        pg.reload(wait_until="load")
        pg.wait_for_timeout(1200)
        pg.click('.ztab[data-tab="memory"]')
        pg.wait_for_timeout(400)
        pg.fill("#brainInput", "@cachetest")
        pg.click("#brainConnect")
        pg.wait_for_timeout(1000)
        check("새로고침 뒤에도 캐시 유지", calls["channel"] == 2, calls)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-desktop-cache.png"), full_page=False)
        ctx.close()
        b.close()


def merge_check(base):
    print("\n[4] 로그인 병합 — 로컬 작업물이 사라지지 않음")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page()
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1200)
        out = pg.evaluate("""() => {
          const L = { clientAt: '2026-12-03T09:00:00Z', history: [{id:'l1', ts: 10, title:'폰에서'}],
                      projects: [{id:'p1', createdAt: 5, title:'로컬 편'}], memo: {items:[{id:'m1', text:'로컬 기억', ts:1}], auto:true} };
          const R = { clientAt: '2026-12-03T10:00:00Z', history: [{id:'r1', ts: 20, title:'PC에서'}],
                      projects: [{id:'p2', createdAt: 6, title:'서버 편'}], memo: {items:[{id:'m2', text:'서버 기억', ts:2}], auto:true} };
          const m = window.ZZIRIT.cloud.merge(L, R);
          return { h: m.history.map(x=>x.id).sort(), p: m.projects.map(x=>x.id).sort(),
                   mm: m.memo.items.map(x=>x.id).sort() };
        }""")
        check("기록 병합(로컬+서버)", out["h"] == ["l1", "r1"], out)
        check("프로젝트 병합", out["p"] == ["p1", "p2"], out)
        check("PD 메모 병합", out["mm"] == ["m1", "m2"], out)
        b.close()


def mobile_checks(base):
    print("\n[5] 모바일 390px — 하단 4탭 · 스텝 · 장르 1줄")
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2, locale="ko-KR")
        pg = ctx.new_page()
        errs = []
        pg.on("console", lambda m: errs.append(m.text[:200]) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(base + "/index.html", wait_until="load")
        pg.wait_for_timeout(1500)
        vis = lambda: pg.evaluate("() => [...document.querySelectorAll('[data-panel]')].filter(p => p.offsetParent !== null).map(p => p.id)")
        check("모바일 첫 화면 스튜디오", vis() == ["panel-home"], vis())
        check("모바일 하단 4탭", pg.locator(".m-tabbar button").count() == 4)
        check("모바일 샘플 탈출 버튼", pg.is_visible("#homeSampleBtnM"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-mobile-studio.png"), full_page=False)
        for tab, pid in (("workspace", "panel-flow"), ("toolbox", "panel-toolbox"), ("memory", "panel-channel"), ("studio", "panel-home")):
            pg.click('.m-tabbar [data-tab="%s"]' % tab)
            pg.wait_for_timeout(450)
            check("모바일 탭 %s → %s" % (tab, pid), vis() == [pid], vis())
            check("모바일 탭 %s 가로 넘침 없음" % tab,
                  pg.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1)
        pg.click('.m-tabbar [data-tab="workspace"]')
        pg.wait_for_timeout(450)
        check("모바일 작업실 4단계 보임", pg.is_visible("#panel-flow .ws-step[data-ws-view='script']"))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-mobile-workspace.png"), full_page=False)
        pg.click("#panel-flow .ws-step[data-ws-view='script']")
        pg.wait_for_timeout(450)
        check("모바일 2단계 이동", vis() == ["panel-script"], vis())
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v42-mobile-script.png"), full_page=False)
        pg.click('.m-tabbar [data-tab="studio"]')
        pg.wait_for_timeout(350)
        pg.click("#panel-home [data-idea-jump]")
        pg.wait_for_timeout(450)
        row = pg.evaluate("(()=>{const r=document.getElementById('ideaFieldRow');return [r.scrollWidth,r.clientWidth,getComputedStyle(r).flexWrap]})()")
        check("모바일 장르 칩 1줄 가로 스크롤", row[0] > row[1] and row[2] == "nowrap", row)
        check("모바일 콘솔 오류 0", not errs, errs[:3])
        ctx.close()
        b.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        desktop_checks(base)
        cache_checks(base)
        merge_check(base)
        mobile_checks(base)
    finally:
        httpd.shutdown()
    print("\n============================================================")
    print("결과: %d 통과 / %d 실패" % (len(passed), len(failed)))
    if failed:
        print("\n실패 목록")
        for n, d in failed[:30]:
            print(" - FAIL", n, str(d)[:200])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
