"""저장된 실제 대화(results/live/*/conversation.json)에 1층 코드 검사를 돌려 결과를 각 파일에 L1로 넣는다."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "app"))
import live_l1
HIST = ROOT / "private" / "my_purchase_history.json"
for f in sorted((ROOT / "results" / "live").glob("*/conversation.json")):
    conv = json.loads(f.read_text(encoding="utf-8"))
    r = live_l1.check_session(f.parent, HIST)
    conv["L1"] = r
    f.write_text(json.dumps(conv, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n## {f.parent.name}  목록 {r['catalog_size']}개 · 첫 질문: {conv['turns'][0]['user'][:30]}")
    for k in ("L1-1_상품실재", "L1-2_숫자", "L1-3_이력인용"):
        v = r[k]
        print(f"- {k}: {v['verdict']}")
        for x in v.get("suspects", []) + v.get("mismatches", []):
            print(f"    · {x}")
    print("  매칭 상품:", ", ".join(sorted({m['name'][:25] for m in r['L1-1_상품실재']['matched']}))[:300])
    print("  이력 인용:", [(c['turn'], c['brand'], c['said'], c['real']) for c in r['L1-3_이력인용']['checked']])

# 목록 파일(index.jsonl)의 각 줄에도 L1 판정을 넣는다
idx = ROOT / "results" / "live" / "index.jsonl"
rows = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines() if l.strip()]
for r in rows:
    f = ROOT / "results" / "live" / r["session"] / "conversation.json"
    if f.exists():
        L = json.loads(f.read_text(encoding="utf-8")).get("L1", {})
        r["L1"] = {k: v["verdict"] for k, v in L.items() if isinstance(v, dict)}
idx.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
