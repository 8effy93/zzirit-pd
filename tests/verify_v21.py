#!/usr/bin/env python3
"""
찌릿PD v2.1 검증 — 아이디어 조건·제외, 쇼츠/롱폼 분리, 롤모델 채널, 프로필 강제 반영,
기억 백업/복구, 연타 쿨다운, 시사회 정책 점검, 방송 구성 플랜 B
실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v21.py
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


def vid(i, title, day, sec, views, likes, comments):
    return {"videoId": "v%d" % i, "url": "", "title": title, "publishedAt": "2026-11-%02d" % day,
            "duration": sec, "durationLabel": "%d:%02d" % (sec // 60, sec % 60),
            "views": views, "likes": likes, "comments": comments}


# 쇼츠 3편(평균이 낮음) + 롱폼 9편 → 분리 통계가 없으면 롱폼 평균이 왜곡된다
MIX_VIDEOS = [
    vid(1, "월 20만 원으로 한 달 먹기 — 결과 공개", 24, 586, 184000, 6200, 412),
    vid(2, "3년 쓴 에어프라이어, 지금 버리세요", 22, 512, 96000, 3100, 188),
    vid(3, "냉장고 재료로 5분 저녁 3가지", 20, 368, 74000, 2400, 96),
    vid(4, "제가 요즘 먹는 것들 소개합니다", 18, 742, 9400, 240, 19),
    vid(5, "마트 5만 원 일주일 장보기 — 영수증 공개", 16, 611, 128000, 4300, 207),
    vid(6, "계란 하나로 만드는 7가지", 14, 421, 121000, 5100, 233),
    vid(7, "다이소 3000원 주방템 6개 후기", 12, 638, 58000, 1900, 88),
    vid(8, "그냥 일상 브이로그 (이사 편)", 10, 906, 7800, 210, 12),
    vid(9, "자취 3년차가 후회하는 가전 3개", 8, 554, 87000, 3300, 174),
    vid(10, "계란 3초 팁", 6, 45, 5200, 180, 9),
    vid(11, "냉장고 정리 10초", 4, 52, 3100, 90, 4),
    vid(12, "장보기 꿀팁 쇼츠", 2, 58, 2400, 70, 3),
]
MIX_PAYLOAD = {
    "ok": True, "handled": "handle",
    "channel": {"id": "UCmix", "title": "자취밥상", "handle": "@jachui", "description": "자취 요리·살림",
                "publishedAt": "2023-01-01", "country": "KR", "thumbnail": "",
                "subscribers": 12400, "views": 1020000, "videoCount": 87, "keywords": ""},
    "videos": MIX_VIDEOS,
    "stats": {"sampleSize": 12, "avgViews": 60000, "medianViews": 58000, "maxViews": 184000, "minViews": 2400,
              "likeRate": 2.6, "commentRate": 0.17, "avgDuration": 480, "source": "youtube-data-api",
              "fetchedAt": "2026-11-30T00:00:00.000Z"},
}
NEWBIE_PAYLOAD = {
    "ok": True, "handled": "handle",
    "channel": {"id": "UCnew", "title": "막 시작한 채널", "handle": "@newbie", "description": "",
                "publishedAt": "2026-11-01", "country": "KR", "thumbnail": "",
                "subscribers": 12, "views": 900, "videoCount": 2, "keywords": ""},
    "videos": [vid(1, "첫 영상입니다", 20, 320, 400, 12, 1), vid(2, "두 번째 영상", 12, 280, 500, 15, 2)],
    "stats": {"sampleSize": 2, "avgViews": 450, "medianViews": 450, "maxViews": 500, "minViews": 400,
              "likeRate": 3.1, "commentRate": 0.3, "avgDuration": 300, "source": "youtube-data-api",
              "fetchedAt": "2026-11-30T00:00:00.000Z"},
}
REF_PAYLOAD = {
    "ok": True, "handled": "handle",
    "channel": {"id": "UCref", "title": "벤치마크 요리", "handle": "@bench", "description": "롤모델 채널",
                "publishedAt": "2021-01-01", "country": "KR", "thumbnail": "",
                "subscribers": 880000, "views": 90000000, "videoCount": 210, "keywords": ""},
    "videos": [vid(i, "벤치마크 고성과 영상 %d" % i, 25 - i, 480 + i * 20, 400000 + i * 9000, 9000, 300) for i in range(1, 7)],
    "stats": {"sampleSize": 6, "avgViews": 430000, "medianViews": 420000, "maxViews": 460000, "minViews": 400000,
              "likeRate": 2.2, "commentRate": 0.1, "avgDuration": 520, "source": "youtube-data-api",
              "fetchedAt": "2026-11-30T00:00:00.000Z"},
}

AI_IDEAS = json.dumps([
    {"kw": "자취 조명", "title": "자취 조명 3번 실험 — 0원", "format": "룰 바꾸기 — 익숙한 방식을 하나만 금지",
     "device": "예산 0원 / 반전: 결과를 0:00에 먼저", "thumb": "0원 조명", "hook": "조명, 돈 0원으로 해봤습니다.",
     "target": "자취 1년차", "why": "롱폼 중간값 기준 · 조건 반영"},
    {"kw": "장보기 영수증", "title": "장보기 영수증 5번 실험 — 3개만", "format": "타임캡슐 — 3개월 뒤 재검증",
     "device": "준비물 3개만 / 반전: 실패한 날 먼저", "thumb": "영수증 공개", "hook": "영수증 3장만 남겼습니다.",
     "target": "1인 가구", "why": "고성과 포맷 기준"},
    {"kw": "냉장고 정리", "title": "냉장고 정리 2번 실험 — 30분", "format": "1:1 토너먼트 — 싼 것 vs 비싼 것",
     "device": "준비 시간 30분 / 반전: 규칙 한 번 바꾸기", "thumb": "30분 정리", "hook": "30분만 써봤습니다.",
     "target": "살림 관심층", "why": "댓글율 기준"},
], ensure_ascii=False)

AI_SCREENING = """## 🎬 종합 판정 — 81점 / 100
**🟡 조건부 — 한 곳만 고치면 통과권입니다.**

### 세그먼트 반응
| 시청자 그룹 | 인원 | 점수 | 코멘트 | 이탈 |
|---|---|---|---|---|
| 10대 | 18명 | 78 | “자막 좋아요” | 약 0:20 |
| 20대 대학생 | 22명 | 80 | “가격 얘기 유용” | 약 1:10 |
| 30대 직장인 | 24명 | 84 | “결론 먼저” | 끝까지 |
| 40대 가장 | 14명 | 72 | “말이 빠름” | 약 2:00 |
| 까칠한 평론가 | 8명 | 66 | “출처가 없음” | 약 3:10 |
| 기존 팬덤 | 10명 | 86 | “이번 화 최고” | 끝까지 |
| 해외 시청자 | 4명 | 68 | “Too much text” | 약 0:40 |

### 이탈 예상 지점
1. **0:18** — 인트로가 길어 첫 이탈
2. **3:40** — 설명이 두 문장 이어짐
3. **7:10** — 결론 전 정체

### 논란·악플 리스크
| 위험 문장 | 심각도 | 대응 |
|---|---|---|
| “이거 무조건 됩니다” | 위험 | “제 기준에서는”으로 한정 |

### 🟨 수익 제한·저작권·유사 기획 점검
| 점검 항목 | 위험도 | 지금 할 일 |
|---|---|---|
| 수익 제한(노란 딱지) | 낮음 | 제한 표현 없음 |
| 저작권(음원·인용) | 주의 | BGM을 무료 음원으로 교체 |
| 유사 기획 차별화 | 보통 | 첫 15초에 조건을 붙이기 |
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

## 🧨 예상 변수 5 + 대비
| 변수 | 터질 때 | 대비 |
|---|---|---|
| 촬영 분량 부족 | 편집 리듬 저하 | 플랜 B: 실패 컷·비하인드 3컷 |
| 현장 돌발 | 촬영 중단 | 플랜 B: 돌발을 위기 구간으로 |
"""


def run():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d/index.html?server=1" % port
    prompts = []
    gen_hits = {"count": 0}

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": 1440, "height": 950}, locale="ko-KR", accept_downloads=True)
        pg = ctx.new_page()
        errors, bad_status = [], []
        pg.on("console", lambda m: errors.append(("console", m.text)) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(("pageerror", str(e))))
        pg.on("response", lambda r: bad_status.append((r.status, r.url)) if r.status >= 400 and "zzirit-pd-api" not in r.url else None)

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
                if "newbie" in url:
                    body = NEWBIE_PAYLOAD
                elif "bench" in url or "@ref" in url:
                    body = REF_PAYLOAD
                else:
                    body = MIX_PAYLOAD
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps(body, ensure_ascii=False))
                return
            if "/api/youtube" in url:
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps({"ok": True, "video": {"videoId": "abc", "title": "월 20만 원으로 한 달 먹기",
                                                                     "viewCount": 184000, "likeCount": 6200, "commentCount": 412,
                                                                     "publishedAt": "2026-11-24"}}, ensure_ascii=False))
                return
            if "/api/generate" in url:
                body = json.loads(route.request.post_data or "{}")
                prompt = body.get("prompt", "")
                prompts.append(prompt)
                gen_hits["count"] += 1
                if "JSON 배열만" in prompt:
                    text = AI_IDEAS
                elif "가상 시청자 100명" in prompt:
                    text = AI_SCREENING
                else:
                    text = AI_SCRIPT
                route.fulfill(status=200, content_type="application/json",
                              headers={"access-control-allow-origin": "*"},
                              body=json.dumps({"ok": True, "text": text, "model": "gemini-3.1-flash-lite"}, ensure_ascii=False))
                return
            route.continue_()

        pg.route("https://zzirit-pd-api.8effy93.workers.dev/**", api)
        pg.goto(base)
        pg.wait_for_timeout(1500)
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(400)

        print("\n[1] 아이디어 조건·제외 UI")
        check("조건 입력칸", pg.is_visible("#ideaCondInput"))
        chips = pg.eval_on_selector_all("#ideaChips [data-idea-chip]", "els=>els.map(e=>e.textContent.trim())")
        check("빠른 선택 칩 5종", chips == ["무예산 0원", "얼굴 비공개", "실내 촬영", "가볍게 짧게", "댓글 토론"], chips)
        check("내 아이디어로 바로 시작 버튼", pg.is_visible("#ideaMine"))
        check("카드 3개", pg.eval_on_selector_all("#ideaGrid .idea-card", "els=>els.length") == 3)
        check("카드마다 별로 버튼", pg.eval_on_selector_all("#ideaGrid .idea-card [data-idea-reject]", "els=>els.length") == 3)

        first_titles = pg.eval_on_selector_all("#ideaGrid .idea-card b", "els=>els.map(e=>e.textContent)")
        check("세부 조건 기본 접힘(v3.5)", pg.evaluate("document.getElementById('ideaAdv').hidden") is True)
        pg.click("#ideaAdvToggle")
        pg.wait_for_timeout(200)
        check("세부 조건 펼치기", pg.is_visible('#ideaChips [data-idea-chip="무예산 0원"]'))
        pg.click('#ideaChips [data-idea-chip="무예산 0원"]')
        pg.wait_for_timeout(400)
        zero_titles = pg.eval_on_selector_all("#ideaGrid .idea-card b", "els=>els.map(e=>e.textContent)")
        check("무예산 칩 → 3선이 실제로 바뀜", zero_titles != first_titles, (first_titles, zero_titles))
        devs = pg.eval_on_selector_all("#ideaGrid .idea-card", "els=>els.map(e=>e.innerText)")
        check("무예산 조건이 제약에 반영(0원/3개만/30분)", any("0원" in t for t in devs) and any(("3개만" in t or "30분" in t) for t in devs), devs[0][:200])

        pg.click('#ideaChips [data-idea-chip="얼굴 비공개"]')
        pg.wait_for_timeout(400)
        hooks = pg.eval_on_selector_all("#ideaGrid .idea-card", "els=>els.map(e=>e.innerText)")
        check("얼굴 비공개 조건이 훅에 반영", all("얼굴 없이" in t for t in hooks), hooks[0][:200])
        saved_cond = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').ideaChips||[]")
        check("조건 칩이 저장됨", "얼굴 비공개" in saved_cond, saved_cond)

        print("\n[2] 별로 → 제외 목록")
        rejected_title = pg.eval_on_selector("#ideaGrid .idea-card b", "e=>e.textContent")
        pg.click("#ideaGrid .idea-card [data-idea-reject]")
        pg.wait_for_timeout(500)
        rej = pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').rejected)||[]")
        check("제외가 저장됨", len(rej) == 1 and rej[0].get("key"), rej)
        now_titles = pg.eval_on_selector_all("#ideaGrid .idea-card b", "els=>els.map(e=>e.textContent)")
        check("제외한 방향은 다시 나오지 않음", rejected_title not in now_titles, (rejected_title, now_titles))
        check("제외 목록 UI 표시", "제외 1건" in pg.inner_text("#ideaRejected"), pg.inner_text("#ideaRejected"))

        print("\n[3] 조건 적용 → 서버 AI 경로")
        pg.fill("#ideaCondInput", "돈 드는 건 빼고, 실내 촬영")
        pg.click("#ideaCondApply")
        pg.wait_for_timeout(1800)
        ai_titles = pg.eval_on_selector_all("#ideaGrid .idea-card > b", "els=>els.map(e=>e.textContent)")
        check("AI가 준 새 3선 표시", ai_titles[:3] == ["자취 조명 3번 실험 — 0원", "장보기 영수증 5번 실험 — 3개만", "냉장고 정리 2번 실험 — 30분"], ai_titles)
        idea_prompt = [x for x in prompts if "JSON 배열만" in x]
        check("AI 프롬프트에 사용자 조건", bool(idea_prompt) and "돈 드는 건 빼고" in idea_prompt[-1], (idea_prompt[-1][:300] if idea_prompt else ""))
        check("AI 프롬프트에 제외 목록", bool(idea_prompt) and "별로라고 한 방향" in idea_prompt[-1], "")
        check("AI 프롬프트에 이전 3선", bool(idea_prompt) and "이전에 제안했던 3선" in idea_prompt[-1], "")
        check("AI 프롬프트에 JSON 계약", "JSON 배열만" in idea_prompt[-1])
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v21-ideas.png"), full_page=True)

        print("\n[4] 내 아이디어로 바로 시작")
        pg.click("#ideaMine")
        pg.wait_for_timeout(700)
        check("방송 구성 화면으로 직행", pg.evaluate("location.hash") == "#script", pg.evaluate("location.hash"))
        check("빈 에피소드 생성", pg.evaluate("(JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').projects||[]).length") >= 1)
        check("주제 칸이 비어 있음", pg.input_value('#panel-script [name="topic"]') == "", pg.input_value('#panel-script [name="topic"]'))

        print("\n[5] 쇼츠 / 롱폼 분리 통계")
        pg.click('.rail [data-nav="channel"]')
        pg.wait_for_timeout(300)
        pg.fill("#brainInput", "@jachui")
        pg.click("#brainConnect")
        pg.wait_for_timeout(1200)
        mem_txt = pg.inner_text("#brainCard")
        forms = pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').memory||{}).forms")
        check("쇼츠 3편 · 롱폼 9편 분리 계산", forms and forms["shorts"]["n"] == 3 and forms["long"]["n"] == 9, forms)
        check("카드에 쇼츠/롱폼 블록", "쇼츠 3편 평균" in mem_txt and "롱폼 9편 평균" in mem_txt, mem_txt[:300])
        base = pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').memory||{}).baseAvg")
        longavg = pg.evaluate("(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').memory||{}).avgLong")
        check("배율 기준이 롱폼 평균", base == longavg, (base, longavg))
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v21-channel.png"), full_page=True)

        print("\n[6] 새 채널 → 롤모델 채널")
        pg.fill("#brainInput", "@newbie")
        pg.click("#brainConnect")
        pg.wait_for_timeout(1200)
        check("영상 3편 미만 안내", "롤모델" in pg.inner_text("#brainStatus"), pg.inner_text("#brainStatus")[:200])
        check("롤모델 입력칸 노출", pg.is_visible("#brainRef"))
        pg.fill("#refInput", "@bench")
        pg.click("[data-ref-connect]")
        pg.wait_for_timeout(1200)
        ref = pg.evaluate("JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}')")
        check("source = reference", ref.get("source") == "reference", ref.get("source"))
        check("배지 '롤모델 채널'", "롤모델" in pg.inner_text("#brainStateBadge"), pg.inner_text("#brainStateBadge"))
        check("메모리 카드에 롤모델 표기", "롤모델" in pg.inner_text("#brainCard"), pg.inner_text("#brainCard")[:200])
        pg.fill('#panel-channel [name="channel"]', "@bench")

        print("\n[6b] 롤모델 메모리 + 조건이 아이디어 AI 프롬프트에 함께")
        pg.click('.rail [data-nav="ideas"]')
        pg.wait_for_timeout(300)
        pg.wait_for_timeout(2700)
        pg.click("#ideasRefresh")
        pg.wait_for_timeout(1800)
        ip = [x for x in prompts if "JSON 배열만" in x][-1]
        check("프롬프트에 참고 채널 메모리 블록", "[참고 채널 메모리" in ip, ip[:300])
        check("프롬프트에 쇼츠/롱폼 분리 라인", "쇼츠(" in ip and "롱폼(" in ip, "")
        check("프롬프트에 사용자 조건 유지", "돈 드는 건 빼고" in ip, "")
        check("프롬프트에 제외 목록 유지", "별로라고 한 방향" in ip, "")

        print("\n[7] 프로필 강제 반영")
        pg.click('[data-profile-open]')
        pg.wait_for_timeout(300)
        pg.select_option("#pf-tone", "cool")
        pg.select_option("#pf-face", "off")
        pg.fill("#pf-budget", "0")
        pg.fill("#pf-limit", "혼자 촬영 · 실내만")
        pg.fill("#pf-taboo", "정치")
        pg.click("#pfSave")
        pg.wait_for_timeout(300)
        prof = pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').profile")
        check("프로필에 금기·촬영 제약 저장", prof.get("taboo") == "정치" and "실내" in (prof.get("limit") or ""), prof)

        pg.click('.rail [data-nav="script"]')
        pg.wait_for_timeout(300)
        pg.fill('#panel-script [name="topic"]', "자취 조명 바꾸기")
        pg.click("#panel-script [data-submit]")
        pg.wait_for_timeout(2200)
        # v3.0: 생성 뒤 PD 메모 자동 학습 호출이 한 번 더 나간다 → 본 생성 프롬프트만 고른다
        gen_only = [x for x in prompts if '장기 기억을 관리하는 PD' not in x]
        gen_prompt = gen_only[-1] if gen_only else prompts[-1]
        check("AI 프롬프트에 말투·얼굴·예산·금기 강제", all(k in gen_prompt for k in ("[내 채널 프로필 조건", "금기", "정치", "얼굴", "예산")), gen_prompt[:400])
        check("참고 채널 헤더로 주입", "참고 채널 메모리" in gen_prompt, gen_prompt[:200])

        print("\n[8] 기억 백업 · 복구")
        pg.click('.rail [data-nav="channel"]')
        pg.wait_for_timeout(300)
        dl = None
        with pg.expect_download() as di:
            pg.click("[data-brain-export]")
            dl = di.value
        fname = dl.suggested_filename
        check("백업 파일 이름", fname.startswith("zzirit-pd-backup-") and fname.endswith(".json"), fname)
        path = dl.path()
        data = json.load(open(path, encoding="utf-8"))
        check("백업에 brain·projects·profile", all(k in data for k in ("brain", "projects", "profile")), list(data.keys()))
        pg.click("[data-brain-clear]")
        pg.wait_for_timeout(400)
        cleared = pg.evaluate("!(JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}').channel || {}).id")
        check("기억 지우기", cleared, cleared)
        pg.set_input_files("#brainImportFile", path)
        pg.wait_for_timeout(900)
        restored = pg.evaluate("JSON.parse(localStorage.getItem('zziritpd.brain.v1')||'{}')")
        check("백업 불러오기로 채널 복구", bool(restored.get("channel")), list(restored.keys()))
        check("복구 후 롤모델 표기 유지", restored.get("source") == "reference", restored.get("source"))
        check("복구 후 프로필 유지", pg.evaluate("JSON.parse(localStorage.getItem('pdstudio.v1')||'{}').profile.taboo") == "정치")

        print("\n[9] 연타 방지")
        before = gen_hits["count"]
        pg.click('.rail [data-nav="script"]')
        pg.wait_for_timeout(300)
        pg.fill('#panel-script [name="topic"]', "연타 테스트")
        pg.press('#panel-script [name="topic"]', "Enter")
        pg.wait_for_timeout(120)
        pg.press('#panel-script [name="topic"]', "Enter")
        pg.wait_for_timeout(2600)
        check("1.5초 내 두 번 제출 → 요청 1회", gen_hits["count"] - before == 1, gen_hits["count"] - before)

        print("\n[10] 서버 rate limit (코드·배포본 동기화)")
        wapi = open(os.path.join(ROOT, "worker-api.js"), encoding="utf-8").read()
        wkr = open(os.path.join(ROOT, "_worker.js"), encoding="utf-8").read()
        check("worker-api.js에 rateLimit", "async function rateLimit" in wapi and "rate_limited" in wapi and "429" in wapi)
        check("_worker.js에도 같은 rate limit", "async function rateLimit" in wkr and "rate_limited" in wkr)
        check("rate limit 안내 문구", "분당" in wapi)

        print("\n[11] 03 시사회 정책 점검 (내장 엔진)")
        pg2 = ctx.new_page()
        err2 = []
        pg2.on("pageerror", lambda e: err2.append(str(e)))
        pg2.goto("http://127.0.0.1:%d/index.html" % port)
        pg2.wait_for_timeout(1200)
        pg2.click('.rail [data-nav="screening"]')
        pg2.wait_for_timeout(250)
        pg2.click("#panel-screening [data-sample]")
        pg2.wait_for_timeout(150)
        pg2.click("#panel-screening [data-submit]")
        pg2.wait_for_timeout(2600)
        s_txt = pg2.inner_text("#out-screening")
        check("시사회에 수익 제한·저작권 점검 섹션", "수익 제한·저작권·유사 기획 점검" in s_txt, s_txt[:300])
        check("노란 딱지 점검 항목", "노란 딱지" in s_txt)
        check("저작권 점검 항목", "저작권" in s_txt)
        s_metrics = pg2.inner_text("#out-screening .metrics")
        check("지표에 정책·저작권 카드", "정책·저작권" in s_metrics, s_metrics[:300])
        check("정책 카드에 숫자", bool(re.search(r"정책·저작권\s*\n?\s*\d", s_metrics)), s_metrics[:200])
        pg2.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v21-screening.png"), full_page=True)

        print("\n[12] 방송 구성 플랜 B (내장 엔진)")
        pg2.click('.rail [data-nav="script"]')
        pg2.wait_for_timeout(250)
        pg2.fill('#panel-script [name="topic"]', "월 20만 원으로 한 달 먹기")
        pg2.press('#panel-script [name="topic"]', "Enter")
        pg2.wait_for_timeout(2600)
        l_txt = pg2.inner_text("#out-script")
        check("플랜 B 항목(촬영 분량 부족)", "촬영 분량" in l_txt and "플랜 B" in l_txt, l_txt[-300:])
        check("플랜 B 항목(현장 돌발)", "현장 돌발" in l_txt)
        check("내장 엔진 오류 0", not err2, err2[:2])
        pg2.close()

        print("\n[13] 콘솔·레이아웃·문구")
        check("콘솔 오류 0건", not errors, errors[:3])
        check("4xx/5xx 0건", not bad_status, bad_status[:3])
        for w in (1440, 1024, 768, 390, 360):
            pg.set_viewport_size({"width": w, "height": 900})
            pg.wait_for_timeout(200)
            sw = pg.evaluate("[document.documentElement.scrollWidth, document.documentElement.clientWidth]")
            check("가로 스크롤 없음 %dpx" % w, sw[0] <= sw[1] + 1, sw)
        leak = []
        for fn in ("index.html", "README.md", "worker-api.js", "_worker.js", "sw.js", "manifest.webmanifest"):
            txt = open(os.path.join(ROOT, fn), encoding="utf-8").read().lower()
            if BAN_KO in txt or BAN_EN in txt:
                leak.append(fn)
        check("대외 파일에 금칙어 0건", not leak, leak)

        pg.set_viewport_size({"width": 390, "height": 844})
        pg.click('.m-tabbar [data-nav="home"]')
        pg.wait_for_timeout(400)
        pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-pd-v21-mobile.png"), full_page=True)

        ctx.close()
        b.close()
    httpd.shutdown()

    print("\n=== 결과: %d 통과 / %d 실패 ===" % (len(passed), len(failed)))
    for n, d in failed:
        print("  FAIL:", n, "→", str(d)[:200])
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(run())
