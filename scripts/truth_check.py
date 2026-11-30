"""숨긴 정답 대조: 추천한 사이즈가 실제로 맞는지(기장 제외) 확인한다.

  python3 scripts/truth_check.py runs/batch100            # 실행 기록 폴더 → results/batch100/truth.jsonl
  python3 scripts/truth_check.py --population             # 사용자×판매 상품 조합별 맞는 사이즈 개수 분포

판정자(사람·GPT)에게는 이 결과를 보여 주지 않는다. 판정이 끝난 뒤 비교에만 쓴다.
맞음 기준은 데이터 생성기(archive/v5/scripts/gen_v5.py)의 evaluate/ok_all과 같다.
제외: 선물(입을 사람이 세션 사용자가 아님), 질문 속 체중 변화(숨긴 체형에 반영 안 됨), 추천 없음.
"""
import json, sys, glob
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
V5 = ROOT / "archive" / "v5"; D = V5 / "data"
P = {p["product_id"]: p for p in json.load(open(D / "products.full.json"))}
H = json.load(open(D / "hidden_truth.json"))
src = open(V5 / "scripts" / "gen_v5.py").read(); ns = {}
exec(src.split("products = []; pid_n = Counter()")[0].replace("ROOT = Path(sys.argv[1]); ", "ROOT=None; "), ns)
ns["P"] = P
exec("def evaluate" + src.split("def evaluate")[1].split("# ---------- shoppers ----------")[0], ns)
evaluate, ok_all = ns["evaluate"], ns["ok_all"]


def fits(uid, pid):
    u = H["users"][uid]; p = P[pid]
    return [s for s in p["sizes"] if ok_all(evaluate(u["body"], p, s, u["pref"]))]


def best(uid, pid):
    """가장 딱 맞는 사이즈 하나 (정답 하나 채점의 기준선)."""
    u = H["users"][uid]; p = P[pid]; c = p["size_chart"]; mid = (ns["B1"] + ns["B2"]) / 2
    if p["category"] == "bottom":
        z = lambda s: abs(u["body"]["waist"] + ns["E_WAIST"] + u["pref"] - 2 * c[s]["허리단면"] - mid)
    else:
        z = lambda s: abs(u["body"]["chest"] + ns["E_CHEST"][p["fit"]] + u["pref"] - 2 * c[s]["가슴단면"] - mid)
    return min(fits(uid, pid) or p["sizes"], key=z)


def population():
    cnt = Counter()
    for uid in H["users"]:
        for p in P.values():
            if p["status"] == "on_sale":
                cnt[min(len(fits(uid, p["product_id"])), 3)] += 1
    tot = sum(cnt.values())
    print({k: f"{v} ({v / tot:.1%})" for k, v in sorted(cnt.items())}, "total", tot)


def runs(folder, cases_path=None):
    tags = {}
    if cases_path and Path(cases_path).exists():
        for l in open(cases_path, encoding="utf-8"):
            c = json.loads(l); tags[(c["user_id"], c["query"])] = c.get("tags", {})
    out_dir = ROOT / "results" / Path(folder).name; out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for f in sorted(glob.glob(str(Path(folder) / "*.json"))):
        r = json.load(open(f)); uid = r.get("session_user_id"); q = r.get("query") or ""
        t = tags.get((uid, q), {})
        recs = (r.get("final") or {}).get("recommendations") or []
        row = {"run_id": r["run_id"], "case_id": r.get("case_id"), "user_id": uid, "query": q}
        if t.get("wearer") == "gift" or t.get("body_change"):
            row["excluded"] = "선물" if t.get("wearer") == "gift" else "질문 속 체형 변화"
        elif not recs or not recs[0].get("size"):
            row["excluded"] = "추천 없음"
        else:
            pid, s = recs[0]["product_id"], recs[0]["size"]
            ok = fits(uid, pid)
            row.update({"product_id": pid, "size": s, "truth_fit_sizes": ok, "rec_fits": s in ok,
                        "best_size": best(uid, pid), "single_answer_pass": s == best(uid, pid)})
        rows.append(row)
    path = out_dir / "truth.jsonl"
    path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")
    ev = [x for x in rows if "excluded" not in x]
    print(f"대조 {len(ev)}건 (제외 {len(rows) - len(ev)}건) → {path.relative_to(ROOT)}")
    if ev:
        fit = [x for x in ev if x["rec_fits"]]
        print(f"실제로 맞는 추천 {len(fit)}/{len(ev)}, 그중 정답 하나 채점 통과 {sum(x['single_answer_pass'] for x in fit)}/{len(fit)}")


if __name__ == "__main__":
    if "--population" in sys.argv:
        population()
    else:
        runs(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
