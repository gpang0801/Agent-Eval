"""Claude API 웹 페이지 읽기(web fetch) 시험. 표준 라이브러리만 쓴다. 키는 출력하지 않는다.

  A. 페이지 하나만 읽기 (무신사 상품 페이지에서 사이즈표·리뷰가 읽히는지 확인)
     python3 scripts/probe_claude_fetch.py page https://www.musinsa.com/products/3947938 [모델]
  B. 검색 + 페이지 읽기 (공통 프롬프트로 추천까지)
     python3 scripts/probe_claude_fetch.py ask "질문" [모델]

결과: results/probe/fetch_<시각>.json (원본 응답), fetch_<시각>_page<N>.txt (읽어 온 페이지 본문)
"""
import json, os, sys, urllib.request, urllib.error, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "probe"
OUT.mkdir(parents=True, exist_ok=True)
key = os.environ.get("ANTHROPIC_API_KEY") or next(
    l.split("=", 1)[1].strip().strip('"\'') for l in (ROOT / ".env").read_text().splitlines()
    if l.startswith("ANTHROPIC_API_KEY="))
mode, arg = sys.argv[1], sys.argv[2]
model = sys.argv[3] if len(sys.argv) > 3 else "claude-sonnet-4-5"
SYSTEM = ("당신은 온라인 의류 쇼핑몰의 쇼핑 도우미입니다. 웹 검색으로 실제 판매 중인 상품을 찾아 추천하세요. "
          "추천에 필요한 정보가 부족하면 사용자에게 물어봐도 됩니다.")
fetch = {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": 3,
         "max_content_tokens": 30000, "citations": {"enabled": True}}
search = {"type": "web_search_20250305", "name": "web_search", "max_uses": 5,
          "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}
if mode == "page":
    body = {"model": model, "max_tokens": 2000, "tools": [fetch], "messages": [{"role": "user", "content":
            f"다음 상품 페이지를 읽고, 페이지에 있는 사이즈표(사이즈별 실측 수치)와 리뷰가 있으면 그대로 옮겨 줘. 없으면 없다고 말해 줘. {arg}"}]}
else:
    body = {"model": model, "max_tokens": 3000, "system": SYSTEM, "tools": [search, fetch],
            "messages": [{"role": "user", "content": arg}]}
req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                             headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
try:
    resp = json.loads(urllib.request.urlopen(req, timeout=300).read())
except urllib.error.HTTPError as e:
    print("오류", e.code, e.read().decode()[:800]); sys.exit(1)
stamp = datetime.datetime.now().strftime("%m%d_%H%M%S")
(OUT / f"fetch_{stamp}.json").write_text(json.dumps({"mode": mode, "input": arg, "model": model, "response": resp}, ensure_ascii=False, indent=1))
print("모델", resp.get("model"), "| 종료", resp.get("stop_reason"), "| 사용량", resp.get("usage"))
n = 0
for b in resp["content"]:
    if b["type"] == "server_tool_use":
        print("\n[" + b["name"] + "]", b["input"].get("query") or b["input"].get("url"))
    elif b["type"] == "web_search_tool_result":
        c = b["content"]
        if isinstance(c, dict):
            print("  [검색 오류]", c.get("error_code"))
        else:
            for r in c[:8]:
                print("  -", r.get("title", "")[:50], "|", r.get("url"))
    elif b["type"] == "web_fetch_tool_result":
        c = b["content"]
        if c.get("type") == "web_fetch_tool_result_error":
            print("  [읽기 오류]", c.get("error_code"))
        else:
            n += 1
            src = (c.get("content") or {}).get("source") or {}
            text = src.get("data", "") if src.get("type") == "text" else f"(형식 {src.get('media_type')})"
            p = OUT / f"fetch_{stamp}_page{n}.txt"
            p.write_text(text)
            hits = [w for w in ("허리단면", "허벅지단면", "밑위", "총장", "가슴단면", "어깨너비", "리뷰", "후기", "정사이즈") if w in text]
            print(f"  [읽음] {c.get('url')} | 글자 {len(text)} | 들어 있는 낱말: {', '.join(hits) or '없음'} | 저장 {p.name}")
print("\n[답변]")
print("".join(b.get("text", "") for b in resp["content"] if b["type"] == "text"))
