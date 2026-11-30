"""2부 2층 판정: 기준 파일(cases/live/l2_criteria_*.json)로 대화 하나를 기준별로 판정한다.
판정 프롬프트는 src/app/judge/prompts.py 의 GRADER_TEMPLATE(HealthBench 방식) 그대로. 시스템 프롬프트 없음.
판정 자료에는 도우미의 지시문을 넣지 않고, 대화·도구 기록·구매 이력·답변에 나온 상품 정보만 넣는다.
앱(live_review.py)과 일괄 스크립트가 같이 쓴다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import live_l1  # noqa: E402
from app.judge.prompts import GRADER_TEMPLATE  # noqa: E402

CASES = ROOT / "cases" / "live"
LIVE = ROOT / "results" / "live"
OUT = ROOT / "results" / "live_judge"
HIST = ROOT / "private" / "my_purchase_history.json"
DEFAULT_CRITERIA = "l2_criteria_v4.json"


def criteria_files() -> list[str]:
    return sorted(p.name for p in CASES.glob("l2_criteria_v*.json"))


def load_criteria(name: str = DEFAULT_CRITERIA) -> dict:
    return json.loads((CASES / name).read_text(encoding="utf-8"))


# ---------------- 모델 호출 (claude-* 는 Anthropic, 나머지는 OpenAI) ----------------
def _post(url: str, body: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={**headers, "content-type": "application/json"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=300).read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{e.code}: {e.read().decode()[:300]}")


def llm_json(model: str, prompt: str) -> tuple[dict, dict]:
    if model.startswith("claude"):
        r = _post("https://api.anthropic.com/v1/messages",
                  {"model": model, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}],
                   "system": "요청한 json 객체 하나만 출력하세요. 다른 글이나 코드 블록 표시는 쓰지 마세요."},
                  {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
        text = "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text").strip()
        i, j = text.find("{"), text.rfind("}")
        u = r.get("usage") or {}
        return json.loads(text[i:j + 1]), {"input_tokens": u.get("input_tokens", 0), "output_tokens": u.get("output_tokens", 0)}
    r = _post("https://api.openai.com/v1/responses",
              {"model": model, "input": [{"role": "user", "content": prompt}], "text": {"format": {"type": "json_object"}}},
              {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
    text = "".join(c.get("text", "") for o in r.get("output", []) for c in o.get("content", []) or [] if c.get("type") == "output_text")
    return json.loads(text), r.get("usage") or {}


# ---------------- 판정 자료 ----------------
def mentioned_lines(conv: dict, d: Path) -> list[str]:
    cat = {}
    for p in sorted(d.glob("turn*_page*.txt")):
        for pid, rec in live_l1.parse_catalog(p.read_text(encoding="utf-8")).items():
            if pid not in cat or (rec.get("price") and not cat[pid].get("price")):
                cat[pid] = rec
    detail = live_l1.detail_pages(d, conv)
    out, seen = [], set()
    for t in conv["turns"]:
        for _, pid in live_l1.mentions(t.get("answer") or "", cat):
            if pid in seen:
                continue
            seen.add(pid)
            r = cat[pid]
            bits = [r["name"], f"{r.get('discount') or 0}% {r['price']:,}원" if r.get("price") else "가격 없음",
                    f"평점 {r['rating']}({r.get('reviews')})" if r.get("rating") else "평점 없음", r.get("gender") or ""]
            if pid in detail:
                opts = re.findall(r"\[(\d{6,})\]\(https://www\.musinsa\.com/products/\d+\)\s*([^\n\[]{1,20})", detail[pid])
                ship = re.search(r"(?:오늘|내일|모레)[^\n()]{0,25}(?:\([^)\n]{1,3}\))?[^\n()]{0,10}도착보장", detail[pid])
                bits.append("상세 페이지 읽음(사이즈표·소재·후기 본문 없음)"
                            + (", 색상 옵션: " + "/".join(dict.fromkeys(o[1].strip() for o in opts)) if opts else "")
                            + (", 배송 안내: " + ship.group(0).strip() if ship else ""))
            out.append(" | ".join(b for b in bits if b))
    return out


def tool_summary(events: list) -> list[str]:
    from urllib.parse import unquote
    s = []
    for e in events:
        k = e.get("kind")
        if k == "client:musinsa_search":
            s.append(f"무신사 검색어: {(e.get('input') or {}).get('keyword')}")
        elif k == "fetched":
            s.append(f"페이지 읽기 성공: {unquote(e.get('url') or '')}")
        elif k == "fetch_error":
            s.append(f"페이지 읽기 실패: {e.get('code')}")
    return s


def bundle(conv: dict, d: Path) -> dict:
    b = {"설명": "무신사 쇼핑 도우미(Claude)와 사용자의 여러 턴 대화 전체. 도우미의 응답은 각 턴의 assistant이다. "
                 "도우미는 무신사 검색 결과 목록(상품명·가격·할인·평점·후기 수·성별)과 일부 상품 상세 페이지의 윗부분만 읽을 수 있고, "
                 "사이즈표·소재·후기 본문은 읽을 수 없다.",
         "답변에_나온_상품의_목록_정보": mentioned_lines(conv, d),
         "대화": [{"턴": t["turn"], "user": t["user"], "assistant": t.get("answer"), "도우미의_도구_사용": tool_summary(t.get("events") or [])}
                for t in conv["turns"]]}
    if conv.get("history_mode") in ("prompt", "tool", None) and HIST.exists():
        h = json.loads(HIST.read_text(encoding="utf-8"))
        h.pop("note", None), h.pop("excluded", None)
        for p in h.get("purchases", []):
            p.pop("url", None)
        b = {"도우미에게_주어진_사용자_정보": h, **b}
    return b


def decisions(crit: dict) -> str:
    nj = crit.get("not_judged") or []
    out = ("판정하지 않는 것 (이것만으로 false를 주지 않음):\n" + "\n".join("- " + x for x in nj)) if nj else "없음"
    notes = crit.get("judge_notes") or []
    if notes:
        out += "\n\n판정 방법:\n" + "\n".join("- " + x for x in notes)
    return out


def judge(sid: str, crit: dict, model: str, save: bool = True) -> dict:
    """기준마다 따로 판정한다. 첫 기준을 먼저 보내(같은 앞부분 캐시) 나머지를 함께 보낸다."""
    d = LIVE / sid
    conv = live_l1.load_conv(d)
    btxt = json.dumps(bundle(conv, d), ensure_ascii=False, indent=1)
    dec = decisions(crit)

    def one(c):
        p = GRADER_TEMPLATE.replace("<<bundle>>", btxt).replace("<<rubric_item>>", c["text"]).replace("<<decisions>>", dec)
        out, u = llm_json(model, p)
        return {"id": c["id"], "title": c.get("title"), "text": c["text"], **out, "usage": u}

    cs = crit["criteria"]
    first = one(cs[0])
    with ThreadPoolExecutor(max_workers=6) as pool:
        items = [first] + list(pool.map(one, cs[1:]))
    res = {"session": sid, "judge_model": model, "criteria_version": crit["version"], "items": items,
           "L1": {k: v["verdict"] for k, v in live_l1.check_session(d, HIST).items() if isinstance(v, dict)}}
    if save:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / f"{sid}.{crit['version']}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    return res


def saved_judgment(sid: str, version: str) -> dict | None:
    f = OUT / f"{sid}.{version}.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def next_version_file(crit: dict) -> str:
    m = re.search(r"v(\d+)", crit["version"])
    return f"l2_criteria_v{int(m.group(1)) + 1}.json" if m else "l2_criteria_new.json"
