#!/usr/bin/env python3
"""
worker-api.js → Pages `_worker.js` 생성기 (Advanced mode)
- Pages 직접 업로드에서도 /api/* 를 서버에서 처리하려면 output 디렉터리에 `_worker.js`가 필요하다.
- 이 스크립트는 worker-api.js의 API 로직을 그대로 가져오고, 마지막 export를
  "API면 처리, 아니면 env.ASSETS로 정적 자산 서빙" 으로 바꾼다.
사용: python3 tools/build_pages_worker.py
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src_path = os.path.join(ROOT, "worker-api.js")
out_path = os.path.join(ROOT, "_worker.js")

src = open(src_path, encoding="utf-8").read()
marker = "export default {"
idx = src.find(marker)
if idx < 0:
    raise SystemExit("worker-api.js에서 export default를 찾지 못했습니다.")
body = src[:idx].rstrip() + "\n"
# handleApi 뒤에 붙은 export { handleApi }; 제거
body = body.replace("export { handleApi };", "").rstrip() + "\n"

pages = body + '''
/* ============================================================
   Cloudflare Pages (Advanced mode) 엔트리
   - /api/* 는 위 API 라우터가 처리
   - 그 밖의 요청은 정적 자산(env.ASSETS)으로 그대로 넘긴다
   ============================================================ */
export default {
  async fetch(request, env, ctx) {
    let url;
    try { url = new URL(request.url); } catch (_) { return env.ASSETS.fetch(request); }
    if (url.pathname === '/api' || url.pathname.startsWith('/api/')) {
      return handleApi(request, env);
    }
    return env.ASSETS.fetch(request);
  },
};
'''

open(out_path, "w", encoding="utf-8").write(pages)
print("wrote", out_path, len(pages), "bytes")
