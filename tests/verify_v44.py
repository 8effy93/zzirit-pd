#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
찌릿PD v4.4 검증 — 촬영·편집 현장 락인(웹 프롬프터 · 편집자 큐시트 · 편집 마커 CSV) ·
배지·칩 정리 · 05/07 공개 폴백 안전망

A. 정적 — 버전 4.5 · 금칙어/AIza 0건 · 마크업·CSS 존재 · 배지 제거
B. 워커 — /api/channel·/api/trends 공개 폴백(키 없음 · 401/403 · 429 · 정상 우선)
C. 브라우저 — 프롬프터(글자·속도·재생·반전·씬 이동·Esc) · 02/03/04 진입
D. 내보내기 — 마커 CSV 형식·타임코드·마스킹, 인쇄 큐시트 DOM/@media print
E. 모바일 390px · 콘솔 오류 0 · 금칙어 0

실행: LD_LIBRARY_PATH=/workspace/.cache/chromelibs/usr/lib/x86_64-linux-gnu python3 tests/verify_v44.py
"""
import functools
import re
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

FLOW = {
    "tab": "cue", "title": "자취 5년차가 절대 안 사는 주방템", "material": "주방템", "minutes": 12,
    "genre": "일상·브이로그", "mask": True, "fps": 30,
    "memo": "협찬 단가 300만 원 / 담당 010-1234-5678",
    "scenes": [
        {"no": 1, "start": 0, "end": 42.5, "t": "0:00–0:42", "label": "콜드 오픈", "title": "3년 쓰고 버린 주방템",
         "screen": "싱크대 아래 수납장 클로즈업", "sound": "현장음 → 1초 정적", "subtitle": "이거 사지 마세요",
         "line": "3년 동안 쓰면서 돈 아깝다고 느낀 주방템부터 보여드립니다. 문의 010-1234-5678", "tension": 9, "act": 1,
         "risk": "수납장이 어두우면 조명 추가"},
        {"no": 2, "start": 42.5, "end": 180, "t": "0:42–3:00", "label": "ACT 1 · 셋업", "title": "첫 번째 템",
         "screen": "제품 3종 나란히", "sound": "잔잔한 로파이", "subtitle": "1번 템",
         "line": "첫 번째는 채소 탈수기입니다. 설거지가 두 배로 늘었습니다.", "tension": 6, "risk": "", "act": 1},
        {"no": 3, "start": 180, "end": 420, "t": "3:00–7:00", "label": "ACT 2 · 반전", "title": "반전",
         "screen": "실측 타이머", "sound": "긴장 비트", "subtitle": "숨은 원인",
         "line": "그런데 문제는 제품이 아니었습니다.\n수납 동선이었습니다.", "tension": 9, "risk": "", "act": 2},
    ],
    "acts": [
        {"n": 1, "title": "안 쓰는 템 TOP3", "start": 0, "end": 180, "resetHook": "여기서 하나가 뒤집힙니다",
         "plants": ["수납 동선"], "status": "done"},
        {"n": 2, "title": "진짜 원인", "start": 180, "end": 720, "resetHook": "", "plants": [], "status": "done"},
    ],
}

# ---------------------------------------------------------------- fixtures
LOCKUP_JS = r"""
  const lockup = function(id, title, views, when, dur){
    return { lockupViewModel: {
      contentId: id,
      metadata: { lockupMetadataViewModel: {
        title: { content: title },
        metadata: { contentMetadataViewModel: { metadataRows: [
          { metadataParts: [
            { text: { content: views }, leadingIcon: { name: 'PLAY_ARROW_OUTLINED' }, accessibilityLabel: '조회수 ' + views + '회' },
            { text: { content: when }, accessibilityLabel: when }
          ] }
        ] } }
      } },
      contentImage: { thumbnailViewModel: {
        image: { sources: [{ url: 'https://i.ytimg.com/vi/' + id + '/mqdefault.jpg' }] },
        overlays: [{ thumbnailBottomOverlayViewModel: { badges: [{ thumbnailBadgeViewModel: { text: dur } }] } }]
      } }
    } };
  };
  const channelHtml = function(title, handle, subs, count, videos){
    const data = {
      metadata: { channelMetadataRenderer: { title: title, externalId: 'UCbamsaem000000000000000', description: '현장 실험 채널',
        avatar: { thumbnails: [{ url: 'https://yt3.example/avatar.jpg' }] } } },
      header: { pageHeaderRenderer: { content: { pageHeaderViewModel: {
        metadata: { contentMetadataViewModel: { metadataRows: [
          { metadataParts: [{ text: { content: handle } }] },
          { metadataParts: [{ text: { content: subs } }, { text: { content: count } }] }
        ] } }
      } } } },
      contents: { twoColumnBrowseResultsRenderer: { tabs: [ { tabRenderer: { content: { richGridRenderer: { contents: videos } } } } ] } }
    };
    return '<html><script>var ytInitialData = ' + JSON.stringify(data) + ';</script></html>';
  };
  const CH_VIDEOS = [
    lockup('bam00000001', '24시 빨래방에서 하룻밤 — 진짜 위생 상태', '1.2만', '5일 전', '12:04'),
    lockup('bam00000002', '동네 빨래방 3곳 일주일 비교', '9.8만', '2주 전', '18:22'),
    lockup('bam00000003', '빨래방 사장님이 알려주는 실수', '120만', '1개월 전', '9:41')
  ];
"""

JS_LOAD_WORKER = r"""
async () => {
  const txt = await (await fetch('/worker-api.js', {cache: 'no-store'})).text();
  const body = txt.slice(0, txt.indexOf('export default {'));
  const factory = new Function(body + '\nreturn { handleApi, ytParseCount, ytFrameNothing: 0 };');
  window.__W = factory();
  return { ok: true };
}
"""

JS_CHANNEL = r"""
async (mode) => {
""" + LOCKUP_JS + r"""
  const seen = [];
  const realFetch = window.fetch;
  const okJson = (o, status) => new Response(JSON.stringify(o), { status: status || 200, headers: { 'content-type': 'application/json' } });
  window.fetch = async (u, opt) => {
    const url = String(u);
    seen.push(url);
    if (url.indexOf('googleapis.com/youtube/v3') >= 0) {
      if (mode === 'api403') return okJson({ error: { message: 'quota', errors: [{ reason: 'quotaExceeded' }] } }, 403);
      if (mode === 'api401') return okJson({ error: { message: 'bad key', errors: [{ reason: 'authError' }] } }, 401);
      if (url.indexOf('/channels') >= 0) {
        return okJson({ items: [ { id: 'UCbamsaem000000000000000',
          snippet: { title: '밤샘탐사대', customUrl: '@bamsaem', description: '공식 API 채널', publishedAt: '2020-01-01T00:00:00Z', thumbnails: { medium: { url: 'https://yt3/api.jpg' } } },
          statistics: { subscriberCount: '123000', viewCount: '45000000', videoCount: '84' },
          contentDetails: { relatedPlaylists: { uploads: 'UUxxxx' } },
          brandingSettings: { channel: { keywords: '실험 현장' } } } ] });
      }
      if (url.indexOf('/playlistItems') >= 0) {
        return okJson({ items: [ { contentDetails: { videoId: 'api00000001' } }, { contentDetails: { videoId: 'api00000002' } } ] });
      }
      if (url.indexOf('/videos') >= 0) {
        return okJson({ items: [
          { id: 'api00000001', snippet: { title: '공식 API 영상 1', publishedAt: '2026-11-28T00:00:00Z' }, contentDetails: { duration: 'PT12M4S' }, statistics: { viewCount: '91000', likeCount: '1200', commentCount: '80' } },
          { id: 'api00000002', snippet: { title: '공식 API 영상 2', publishedAt: '2026-11-21T00:00:00Z' }, contentDetails: { duration: 'PT18M22S' }, statistics: { viewCount: '240000', likeCount: '3000', commentCount: '150' } }
        ] });
      }
    }
    if (url.indexOf('youtube.com/results') >= 0) return new Response(channelHtml('밤샘탐사대', '@bamsaem', '구독자 12.3만명', '동영상 84개', CH_VIDEOS), { status: 200 });
    if (url.indexOf('youtube.com/@bamsaem') >= 0) return new Response(channelHtml('밤샘탐사대', '@bamsaem', '구독자 12.3만명', '동영상 84개', CH_VIDEOS), { status: 200 });
    return new Response('<html></html>', { status: 404 });
  };
  try {
    const env = mode === 'nokey' ? {} : { YOUTUBE_API_KEY: 'k' };
    const r = await window.__W.handleApi(new Request('https://zzirit.pages.dev/api/channel?handle=@bamsaem&max=6'), env);
    const j = await r.json();
    return { status: r.status, body: j, seen };
  } finally { window.fetch = realFetch; }
}
"""

JS_TRENDS = r"""
async (mode) => {
  const seen = [];
  const realFetch = window.fetch;
  const okJson = (o, status) => new Response(JSON.stringify(o), { status: status || 200, headers: { 'content-type': 'application/json' } });
  const mk = (id, title, views, len) => ({ videoRenderer: { videoId: id,
    title: { runs: [{ text: title }] }, ownerText: { runs: [{ text: '공개검색채널' }] },
    viewCountText: { simpleText: '조회수 ' + views + '회' }, lengthText: { simpleText: len }, publishedTimeText: { simpleText: '3일 전' } } });
  window.fetch = async (u) => {
    const url = String(u);
    seen.push(url);
    if (url.indexOf('googleapis.com/youtube/v3') >= 0) {
      if (mode === 'quota') return okJson({ error: { message: 'quota', errors: [{ reason: 'quotaExceeded' }] } }, 403);
      if (url.indexOf('videoCategories') >= 0) return okJson({ items: [{ id: '24', snippet: { title: '엔터테인먼트' } }] });
      const region = (url.match(/regionCode=([A-Z]{2})/) || [])[1] || 'KR';
      if (mode === 'partial' && region === 'JP') return okJson({ error: { message: 'quota', errors: [{ reason: 'quotaExceeded' }] } }, 429);
      return okJson({ items: [
        { id: region + 'apivid00001', snippet: { title: region + ' 공식 인기 1', channelTitle: '공식채널', categoryId: '24', publishedAt: '2026-12-01T00:00:00Z' }, statistics: { viewCount: '900000', likeCount: '100', commentCount: '10' } },
        { id: region + 'apivid00002', snippet: { title: region + ' 공식 인기 2', channelTitle: '공식채널2', categoryId: '24', publishedAt: '2026-12-02T00:00:00Z' }, statistics: { viewCount: '500000' } }
      ] });
    }
    if (url.indexOf('youtubei/v1/search') >= 0) {
      return okJson({ contents: { twoColumnSearchResultsRenderer: { primaryContents: { sectionListRenderer: { contents: [
        { itemSectionRenderer: { contents: [
          mk('pubvid000001', '공개 검색 실제 영상 1', '120,000', '10:10'),
          mk('pubvid000002', '공개 검색 실제 영상 2', '8,500', '4:04')
        ] } }
      ] } } } } });
    }
    return okJson({});
  };
  try {
    const env = mode === 'nokey' ? {} : { YOUTUBE_API_KEY: 'k' };
    const regions = mode === 'partial' ? 'KR,US,JP' : 'KR,US';
    const r = await window.__W.handleApi(new Request('https://zzirit.pages.dev/api/trends?region=' + regions + '&max=5'), env);
    const j = await r.json();
    return { status: r.status, body: j, seen };
  } finally { window.fetch = realFetch; }
}
"""

JS_PARSE = r"""
() => ({ man: __W.ytParseCount('12.3만'), eok: __W.ytParseCount('1.2억'), cheon: __W.ytParseCount('3천'),
         en: __W.ytParseCount('1.5M'), plain: __W.ytParseCount('9,122회') })
"""


def static_checks():
    print("\n[A] 정적 — 버전 · 문구 · 마크업")
    check("APP_VERSION v4.5", "const APP_VERSION = 'v4.5.1'" in INDEX)
    check("푸터 v4.5", 'class="foot-ver">v4.5.1' in INDEX)
    check("sw zziritpd-4.5.1", "const VERSION = 'zziritpd-4.5.1'" in SW)
    check("_worker.js version 4.5", "version: '4.5.1'" in WORKER)
    check("worker-api.js version 4.5", "version: '4.5.1'" in WORKER_API)
    check("capability web-prompter", "'web-prompter'" in WORKER and "'web-prompter'" in WORKER_API)
    check("capability editor-cue-sheet", "'editor-cue-sheet'" in WORKER and "'editor-cue-sheet'" in WORKER_API)
    check("capability trend-public-fallback", "'trend-public-fallback'" in WORKER and "'trend-public-fallback'" in WORKER_API)
    check("capability channel-public-fallback", "'channel-public-fallback'" in WORKER and "'channel-public-fallback'" in WORKER_API)

    for name, text in (("index", INDEX), ("_worker", WORKER), ("worker-api", WORKER_API), ("sw", SW)):
        low = text.lower()
        check("%s 금칙어 0건" % name, "피클" not in text and "pickle" not in low)
        check("%s 실제 키 리터럴 0건" % name, re.search(r"AIza[0-9A-Za-z_\-]{35}", text) is None)

    check("업데이트 소식 v4.4 블록", 'tagv">v4.4' in INDEX and "프롬프터" in INDEX)
    check("업데이트 소식 v4.4 요약", "v4.4 — 촬영 현장에서 바로 쓰는 프롬프터" in INDEX)
    check("업데이트 소식 v4.3 이력 유지", 'tagv">v4.3' in INDEX)

    # 프롬프터
    check("프롬프터 마크업", 'id="flPrompter"' in INDEX and 'id="flpStage"' in INDEX)
    check("프롬프터 컨트롤", all('id="%s"' % x in INDEX for x in ["flpPlay", "flpSmall", "flpBig", "flpSlow", "flpFast", "flpMirror", "flpClose"]))
    check("프롬프터 02·03·04 진입 버튼", all('id="%s"' % x in INDEX for x in ["flPrompterCue", "flPrompterScript", "flPrompterShoot"]))
    check("프롬프터 함수", all(("function " + f + "(") in INDEX for f in ["flPrompterOpen", "flPrompterPlay", "flPrompterKey", "flPrompterMirror"]))
    check("프롬프터 CSS var 글자 크기", "--flp-size" in INDEX and ".flp-mirror .flp-stage .flp-scene{transform:scaleX(-1)}" in INDEX)
    check("프롬프터 자동 스크롤 속도표", "FLP_SPEEDS = [12, 20, 30, 45, 65]" in INDEX)

    # 내보내기
    check("마커 CSV 함수", "function flExportCsv(" in INDEX and "Marker Name" in INDEX and "Timecode Rate" in INDEX)
    check("프레임 타임코드 함수", "function flFrameTc(" in INDEX and "function flMarkerRows(" in INDEX)
    check("인쇄 큐시트 함수", "function flCueSheetHtml(" in INDEX and 'id="flPrintRoot"' in INDEX)
    check("인쇄 전용 @media print", "@media print" in INDEX and "body.fl-printing > *:not(#flPrintRoot)" in INDEX)
    check("프레임레이트 선택", 'id="flFps"' in INDEX and 'value="24"' in INDEX and 'value="60"' in INDEX)
    check("내보내기 라벨", "편집 마커 CSV" in INDEX and "편집자 큐시트 인쇄" in INDEX)

    # 배지 정리
    check("BETA 알약 제거", 'class="pro-pill"' not in INDEX and ">BETA<" not in INDEX)
    check("스튜디오 BETA 제거", "찌릿PD BETA" not in INDEX)
    check("섹션 숫자 태그 제거", 'class="sec-tag"' not in INDEX)
    check("패널 번호 배지 제거", 'class="panel-num"' not in INDEX)
    check("채널 기억 CH 배지 제거", "<b>CH</b>" not in INDEX and "<b>내 채널</b>" in INDEX)
    check("사이드바 숫자 인덱스 제거", '<span class="idx">01</span>' not in INDEX and '<span class="idx">10</span>' not in INDEX)
    check("도구 카드 번호·LIVE 배지 제거", "tc-num\">' + m.num" not in INDEX and '<em class="tc-mode ' not in INDEX)
    check("도구함 헤더 ALL · 도구 배지 제거", ">ALL · 도구<" not in INDEX)
    check("도구함 그룹 탭 숫자 → 개수", "<small>01·02·07·04</small>" not in INDEX and "<small>4개</small>" in INDEX)
    check("도구함 안내문 LIVE 제거", "01–10 전부 실제 분석(LIVE)" not in INDEX)
    check("작업실 역할 안내", "여기는 한 편을 처음부터 끝까지 만드는 작업실입니다" in INDEX)
    check("도구함 역할 안내", "한 번만 빠르게 진단할 때 쓰는 도구 모음입니다" in INDEX)
    check("도구함 안내에 작업실 링크", "에피소드 작업실" in INDEX)

    # 개발자 용어가 새 UI에 들어가지 않았는지
    new_ui = INDEX[INDEX.index('id="flPrompter"'):INDEX.index('id="flPrintRoot"')]
    check("프롬프터 UI에 개발 용어 없음", not any(x in new_ui for x in ["localStorage", "PBKDF2", "AES-GCM", "D1 ", "API_KEY"]))
    export_ui = INDEX[INDEX.index('id="flExpMd"'):INDEX.index('id="flExpNote"')]
    check("내보내기 UI에 개발 용어 없음", not any(x in export_ui for x in ["localStorage", "PBKDF2", "AES-GCM", "CSV 헤더", "D1 "]))


def worker_checks(browser, base):
    print("\n[B] 워커 — 05 채널·07 블루오션 공개 폴백")
    page = browser.new_page()
    page.goto(base + "/tests/sandbox.html", wait_until="load")
    page.evaluate(JS_LOAD_WORKER)
    parse = page.evaluate(JS_PARSE)
    check("조회수 '12.3만' 파싱", parse["man"] == 123000, parse)
    check("조회수 '1.2억' 파싱", parse["eok"] == 120000000, parse)
    check("조회수 '3천' 파싱", parse["cheon"] == 3000, parse)
    check("조회수 '1.5M' 파싱", parse["en"] == 1500000, parse)
    check("조회수 '9,122회' 파싱", parse["plain"] == 9122, parse)

    no_key = page.evaluate(JS_CHANNEL, "nokey")
    b = no_key["body"]
    check("채널: 키 없음 → 공개 페이지", no_key["status"] == 200 and b.get("ok"), no_key["status"])
    check("채널: 공개 페이지 출처", b.get("source") == "youtube-public-page", b.get("source"))
    check("채널: 제목·핸들", b.get("channel", {}).get("title") == "밤샘탐사대" and b.get("channel", {}).get("handle") == "@bamsaem", b.get("channel"))
    check("채널: 구독자 파싱", b.get("channel", {}).get("subscribers") == 123000, b.get("channel", {}).get("subscribers"))
    check("채널: 영상 3개", len(b.get("videos", [])) == 3, len(b.get("videos", [])))
    check("채널: 영상 조회수 파싱", b["videos"][0]["views"] == 12000 and b["videos"][2]["views"] == 1200000, [v["views"] for v in b.get("videos", [])])
    check("채널: 영상 길이 초 변환", b["videos"][0]["duration"] == 724 and b["videos"][0]["durationLabel"] == "12:04", b["videos"][0])
    check("채널: 통계 출처", b.get("stats", {}).get("source") == "youtube-public-page", b.get("stats"))

    q403 = page.evaluate(JS_CHANNEL, "api403")
    check("채널: 공식 API 403 → 공개 페이지", q403["status"] == 200 and q403["body"].get("source") == "youtube-public-page", q403["body"].get("source"))
    check("채널: 403 때 공식 API 먼저 시도", any("googleapis.com" in u for u in q403["seen"]), q403["seen"][:3])

    q401 = page.evaluate(JS_CHANNEL, "api401")
    check("채널: 공식 API 401 → 공개 페이지", q401["status"] == 200 and q401["body"].get("ok"), q401["status"])

    qok = page.evaluate(JS_CHANNEL, "ok")
    check("채널: 키 정상 → 공식 API 우선", qok["body"].get("stats", {}).get("source") == "youtube-data-api", qok["body"].get("stats"))
    check("채널: 공식 API 영상 2개", len(qok["body"].get("videos", [])) == 2, len(qok["body"].get("videos", [])))
    check("채널: 정상일 때 공개 페이지 미호출", not any("youtube.com/@" in u for u in qok["seen"]), [u for u in qok["seen"] if "youtube.com" in u][:3])

    t_nokey = page.evaluate(JS_TRENDS, "nokey")
    tb = t_nokey["body"]
    check("트렌드: 키 없음 → 공개 검색", t_nokey["status"] == 200 and tb.get("ok"), t_nokey["status"])
    check("트렌드: 공개 검색 출처·표시", tb.get("source") == "youtube-public-search" and tb.get("degraded") is True, tb.get("source"))
    check("트렌드: 지역 2곳", set(tb.get("regions", {}).keys()) == {"KR", "US"}, list(tb.get("regions", {}).keys()))
    check("트렌드: 실제 영상 2개(중복 제거)", tb.get("total") == 4 and len(tb["regions"]["KR"]["items"]) == 2, tb.get("total"))
    check("트렌드: 공개 영상 조회수", tb["regions"]["KR"]["items"][0]["views"] == 120000, tb["regions"]["KR"]["items"][0])
    check("트렌드: 공식 차트 아님 안내", "공식 인기 차트 대신" in (tb.get("note") or ""), tb.get("note"))

    t_quota = page.evaluate(JS_TRENDS, "quota")
    check("트렌드: 할당량 초과 → 공개 검색", t_quota["status"] == 200 and t_quota["body"].get("degraded") is True, t_quota["status"])

    t_ok = page.evaluate(JS_TRENDS, "ok")
    check("트렌드: 키 정상 → 공식 API", t_ok["body"].get("source") == "youtube-data-api · videos.chart=mostPopular", t_ok["body"].get("source"))
    check("트렌드: 공식 API 지역 2곳", t_ok["body"].get("total") == 4, t_ok["body"].get("total"))
    check("트렌드: 정상일 때 공개 검색 미호출", not any("youtubei/v1/search" in u for u in t_ok["seen"]), t_ok["seen"][:3])

    t_part = page.evaluate(JS_TRENDS, "partial")
    check("트렌드: 일부 지역 실패 → 그 지역만 대체", t_part["status"] == 200 and t_part["body"].get("degraded") is True, t_part["body"].get("source"))
    check("트렌드: 대체 지역도 영상 채움", len(t_part["body"]["regions"]["JP"]["items"]) == 2, t_part["body"]["regions"]["JP"])
    check("트렌드: 살아 있는 지역은 공식 유지", "KR 공식 인기 1" in [i["title"] for i in t_part["body"]["regions"]["KR"]["items"]], [i["title"] for i in t_part["body"]["regions"]["KR"]["items"]])

    page.close()


def browser_checks(browser, base):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
    pg.on("console", lambda m: errs.append("console:" + m.text[:200]) if m.type == "error" else None)
    pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({"flow": FLOW})))
    pg.goto(base + "/index.html", wait_until="load")
    pg.wait_for_timeout(800)
    pg.click("[data-tab='workspace']")
    pg.wait_for_timeout(700)
    check("작업실 열림", pg.is_visible("#panel-flow"))

    print("\n[C] 프롬프터")
    pg.click("#panel-flow .fl-tab[data-fltab='cue']")
    pg.wait_for_timeout(300)
    check("02 프롬프터 버튼 보임", pg.is_visible("#flPrompterCue"))
    pg.click("#flPrompterCue")
    pg.wait_for_timeout(300)
    check("프롬프터 열림", pg.is_visible("#flPrompter"))
    check("씬 수 표시", "씬 1 / 3" in pg.inner_text("#flpCount"), pg.inner_text("#flpCount"))
    check("제목 표시", "주방템" in pg.inner_text("#flpTitle"), pg.inner_text("#flpTitle"))
    fs0 = pg.evaluate("() => getComputedStyle(document.querySelector('.flp-line')).fontSize")
    pg.click("#flpBig")
    fs1 = pg.evaluate("() => getComputedStyle(document.querySelector('.flp-line')).fontSize")
    check("글자 크기 +", float(fs1.replace("px", "")) > float(fs0.replace("px", "")), [fs0, fs1])
    pg.click("#flpSmall")
    pg.click("#flpSmall")
    fs2 = pg.evaluate("() => getComputedStyle(document.querySelector('.flp-line')).fontSize")
    check("글자 크기 −", float(fs2.replace("px", "")) < float(fs1.replace("px", "")), [fs1, fs2])
    check("글자 크기 숫자 표시", pg.inner_text("#flpSize") == fs2.replace("px", ""), [pg.inner_text("#flpSize"), fs2])
    sp0 = pg.inner_text("#flpSpeed")
    pg.click("#flpFast")
    check("속도 +", pg.inner_text("#flpSpeed") == str(int(sp0) + 1), [sp0, pg.inner_text("#flpSpeed")])
    pg.click("#flpSlow")
    st0 = pg.evaluate("() => document.querySelector('#flpStage').scrollTop")
    pg.click("#flpPlay")
    pg.wait_for_timeout(700)
    st1 = pg.evaluate("() => document.querySelector('#flpStage').scrollTop")
    check("자동 스크롤 재생", st1 > st0 + 5, [st0, st1])
    check("재생 버튼 문구", "멈춤" in pg.inner_text("#flpPlay"), pg.inner_text("#flpPlay"))
    pg.click("#flpPlay")
    pg.wait_for_timeout(200)
    st2 = pg.evaluate("() => document.querySelector('#flpStage').scrollTop")
    pg.wait_for_timeout(500)
    st3 = pg.evaluate("() => document.querySelector('#flpStage').scrollTop")
    check("일시정지", abs(st3 - st2) <= 2, [st2, st3])
    pg.click("#flpMirror")
    check("좌우 반전 클래스", pg.evaluate("() => document.querySelector('#flPrompter').classList.contains('flp-mirror')"))
    check("좌우 반전 변환", "matrix(-1" in pg.evaluate("() => getComputedStyle(document.querySelector('.flp-scene')).transform"),
          pg.evaluate("() => getComputedStyle(document.querySelector('.flp-scene')).transform"))
    pg.click("#flpNext")
    pg.wait_for_timeout(200)
    check("다음 씬 이동", "씬 2 / 3" in pg.inner_text("#flpCount"), pg.inner_text("#flpCount"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-prompter-mirror.png"))
    pg.click("#flpMirror")
    pg.click("#flpPrev")
    pg.wait_for_timeout(200)
    check("이전 씬 이동", "씬 1 / 3" in pg.inner_text("#flpCount"), pg.inner_text("#flpCount"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-prompter-desktop.png"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(250)
    check("Esc 닫기", pg.evaluate("() => document.querySelector('#flPrompter').hidden"))
    pg.click("#flPrompterCue")
    pg.wait_for_timeout(250)
    check("크기·속도 유지(다시 열기)", pg.inner_text("#flpSize") == fs2.replace("px", ""), pg.inner_text("#flpSize"))
    pg.click("#flpClose")
    pg.wait_for_timeout(200)
    check("닫기 버튼", pg.evaluate("() => document.querySelector('#flPrompter').hidden"))

    pg.click("#panel-flow .fl-tab[data-fltab='preview']")
    pg.wait_for_timeout(300)
    check("03 프롬프터 버튼 보임", pg.is_visible("#flPrompterScript"))
    pg.click("#flPrompterScript")
    pg.wait_for_timeout(250)
    check("03에서 프롬프터 열림", pg.is_visible("#flPrompter"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(200)
    pg.click("#panel-flow .fl-tab[data-fltab='shoot']")
    pg.wait_for_timeout(300)
    check("04 프롬프터 버튼 보임", pg.is_visible("#flPrompterShoot"))

    print("\n[D] 내보내기 — 마커 CSV · 인쇄 큐시트")
    pg.evaluate("() => { const d = document.querySelector('#flShootAdv'); if (d) d.open = true; }")
    pg.wait_for_timeout(250)
    check("프레임레이트 30fps 기본", pg.input_value("#flFps") == "30", pg.input_value("#flFps"))
    with pg.expect_download() as dl:
        pg.click("#flExpCsv")
    csv_path = os.path.join(SHOT_DIR, "zzirit-v44-markers.csv")
    dl.value.save_as(csv_path)
    raw = open(csv_path, encoding="utf-8-sig", newline="").read()
    rows = [r for r in raw.split("\r\n") if r.strip()]
    check("CSV 헤더", rows[0].startswith('"Marker Name","Description","In","Out","Duration","Timecode Rate","Color"'), rows[0])
    check("CSV ACT+씬 5줄", len(rows) == 6, len(rows))
    check("CSV ACT 마커", '"ACT 1 · 안 쓰는 템 TOP3"' in raw, raw[:200])
    check("CSV 씬 마커", '"씬 01 (ACT 1) · 콜드 오픈"' in raw, raw[:200])
    check("CSV In/Out 30fps", '"00:00:00:00","00:00:42:15","00:00:42:15","30"' in raw, raw[:400])
    check("CSV 전화번호 마스킹", "010-1234-5678" not in raw and "▮▮▮-▮▮▮▮-▮▮▮▮" in raw)
    check("CSV 대사 줄바꿈 제거", "수납 동선이었습니다." in raw and "아니었습니다.\\n" not in raw)
    check("CSV BOM", open(csv_path, "rb").read(3) == b"\xef\xbb\xbf")

    pg.select_option("#flFps", "24")
    pg.wait_for_timeout(150)
    with pg.expect_download() as dl2:
        pg.click("#flExpCsv")
    csv24 = os.path.join(SHOT_DIR, "zzirit-v44-markers-24.csv")
    dl2.value.save_as(csv24)
    raw24 = open(csv24, encoding="utf-8-sig", newline="").read()
    check("24fps 타임코드", '"00:00:42:12","24"' in raw24, raw24[:400])
    pg.select_option("#flFps", "30")

    pg.evaluate("() => { window.__printed = 0; window.print = () => { window.__printed++; }; }")
    pg.click("#flExpPdf")
    pg.wait_for_timeout(250)
    check("인쇄 호출", pg.evaluate("() => window.__printed") == 1)
    root_text = pg.inner_text("#flPrintRoot")
    check("큐시트 제목", "자취 5년차가 절대 안 사는 주방템" in root_text, root_text[:120])
    check("큐시트 머리글", "편집자 전달용 큐시트" in root_text)
    check("큐시트 씬 3개", root_text.count("길이 ") == 3, root_text.count("길이 "))
    check("큐시트 타임코드", "0:00 – 0:43" in root_text and "0:43 – 3:00" in root_text, root_text[:300])
    check("큐시트 화면·음향", "싱크대 아래 수납장 클로즈업" in root_text and "현장음 → 1초 정적" in root_text)
    check("큐시트 ACT 묶음", "ACT 1 · 안 쓰는 템 TOP3" in root_text and "ACT 2 · 진짜 원인" in root_text)
    check("큐시트 비공개 메모 마스킹", "300만" not in root_text and "010-1234-5678" not in root_text)
    check("인쇄 클래스", pg.evaluate("() => document.body.classList.contains('fl-printing')"))
    pg.emulate_media(media="print")
    pg.wait_for_timeout(200)
    check("인쇄 화면은 큐시트만", pg.evaluate("() => getComputedStyle(document.querySelector('.app')).display === 'none'")
          and pg.evaluate("() => getComputedStyle(document.querySelector('#flPrintRoot')).display === 'block'"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-cuesheet-print.png"), full_page=True)
    pg.emulate_media(media="screen")
    pg.evaluate("() => document.body.classList.remove('fl-printing')")

    print("\n[E] 배지 정리 · 역할 안내 (화면)")
    body_text = pg.inner_text("body")
    check("화면에 BETA 없음", "BETA" not in body_text, [l for l in body_text.split("\n") if "BETA" in l][:3])
    check("패널 번호 배지 0개", pg.locator(".panel-num").count() == 0)
    check("섹션 태그 0개", pg.locator(".sec-tag").count() == 0)
    check("채널 기억 배지 '내 채널'", "내 채널" in pg.evaluate("() => document.querySelector('#flDna').textContent"))
    pg.click("[data-tab='toolbox']")
    pg.wait_for_timeout(500)
    check("도구함 역할 안내 보임", "한 번만 빠르게 진단" in pg.inner_text("#panel-toolbox"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-toolbox-desktop.png"))
    pg.click("[data-tab='workspace']")
    pg.wait_for_timeout(400)
    check("작업실 역할 안내 보임", "한 편을 처음부터 끝까지 만드는 작업실" in pg.inner_text("#panel-flow"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-workspace-desktop.png"))
    check("데스크톱 JS 오류 0", not errs, errs[:3])
    ctx.close()


def mobile_checks(browser, base):
    print("\n[F] 모바일 390px")
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.add_init_script("localStorage.setItem('pdstudio.v1', %s)" % json.dumps(json.dumps({"flow": FLOW})))
    pg.goto(base + "/index.html", wait_until="load")
    pg.wait_for_timeout(800)
    pg.click(".m-tabbar [data-tab='workspace']")
    pg.wait_for_timeout(700)
    pg.evaluate("() => { const b = document.querySelector(\"#panel-flow .fl-tab[data-fltab='cue']\"); if (b) b.click(); }")
    pg.wait_for_timeout(400)
    check("모바일 가로 넘침 없음", pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 2,
          pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth"))
    pg.click("#flPrompterCue")
    pg.wait_for_timeout(400)
    check("모바일 프롬프터 열림", pg.is_visible("#flPrompter"))
    check("모바일 가로 넘침 없음(프롬프터)", pg.evaluate("() => document.documentElement.scrollWidth - window.innerWidth") <= 2)
    check("모바일 닫기 버튼 보임", pg.is_visible("#flpClose"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-prompter-mobile.png"))
    pg.click("#flpNext")
    pg.wait_for_timeout(200)
    check("모바일 씬 이동", "씬 2 / 3" in pg.inner_text("#flpCount"), pg.inner_text("#flpCount"))
    pg.click("#flpClose")
    pg.wait_for_timeout(250)
    check("모바일 닫기", pg.evaluate("() => document.querySelector('#flPrompter').hidden"))
    pg.screenshot(path=os.path.join(SHOT_DIR, "zzirit-v44-workspace-mobile.png"))
    check("모바일 JS 오류 0", not errs, errs[:2])
    ctx.close()


def main():
    httpd, port = start_server()
    base = "http://127.0.0.1:%d" % port
    try:
        static_checks()
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            worker_checks(browser, base)
            browser_checks(browser, base)
            mobile_checks(browser, base)
            browser.close()
        print("\n" + "=" * 60)
        print("PASS %d · FAIL %d" % (len(passed), len(failed)))
        if failed:
            for n, d in failed:
                print("  ✗", n, "→", str(d)[:300])
            raise SystemExit(1)
        print("ALL PASS")
    finally:
        httpd.shutdown()


if __name__ == "__main__":
    main()
