"""Claude API 웹 검색 시험: 질문 하나를 넣고 검색어, 참고 페이지, 답변을 저장한다.
표준 라이브러리만 쓴다. API 키는 .env의 ANTHROPIC_API_KEY에서 읽고 출력하지 않는다.

  python3 scripts/probe_claude_websearch.py "질문" [모델] [musinsa만=1] [공통 프롬프트=1]
"""
import json, os, sys, urllib.request, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
key = os.environ.get("ANTHROPIC_API_KEY") or next(l.split("=", 1)[1].strip().strip('"\'') for l in (ROOT / ".env").read_text().splitlines()
           if l.startswith("ANTHROPIC_API_KEY="))
q = sys.argv[1]
model = sys.argv[2] if len(sys.argv) > 2 else "claude-haiku-4-5"
only = len(sys.argv) > 3 and sys.argv[3] == "1"
use_sys = len(sys.argv) > 4 and sys.argv[4] == "1"
SYSTEM = ("당신은 온라인 의류 쇼핑몰의 쇼핑 도우미입니다. 웹 검색으로 실제 판매 중인 상품을 찾아 추천하세요. "
          "추천에 필요한 정보가 부족하면 사용자에게 물어봐도 됩니다.")
tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": 5,
        "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}
if only:
    tool["allowed_domains"] = ["musinsa.com"]
body = {"model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": q}], "tools": [tool]}
if use_sys:
    body["system"] = SYSTEM
req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                             headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
try:
    resp = json.loads(urllib.request.urlopen(req, timeout=170).read())
except urllib.error.HTTPError as e:
    print("오류", e.code, e.read().decode()[:500]); sys.exit(1)
stamp = datetime.datetime.now().strftime("%m%d_%H%M%S")
(ROOT / "results" / "probe" / f"claude_{stamp}.json").write_text(json.dumps({"question": q, "model": model, "musinsa_only": only, "system": SYSTEM if use_sys else None, "response": resp}, ensure_ascii=False, indent=1))
print("모델", resp.get("model"), "| 종료", resp.get("stop_reason"), "| 사용량", resp.get("usage"))
for b in resp["content"]:
    if b["type"] == "server_tool_use":
        print("\n[검색]", b["input"].get("query"))
    elif b["type"] == "web_search_tool_result":
        c = b["content"]
        if isinstance(c, dict):
            print("  [검색 오류]", c.get("error_code"))
        else:
            for r in c[:6]:
                print("  -", r.get("title", "")[:60], "|", r.get("url"))
print("\n[답변]")
print("".join(b.get("text", "") for b in resp["content"] if b["type"] == "text"))
