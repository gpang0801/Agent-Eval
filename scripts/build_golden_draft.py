"""묶음 100의 지피티 판정(v3.7)으로 골든셋 초안을 만든다. 사람 판정 전 임시본."""
import json, collections, pathlib
R = pathlib.Path(".")
cases = {c["case_id"]: c for c in map(json.loads, open(R/"cases/batch100/batch100_v1.jsonl"))}
truth = {t["run_id"]: t for t in map(json.loads, open(R/"results/batch100/truth.jsonl"))}
gpt = {g["run_id"]: g for g in map(json.loads, open(R/"labels/judge/gpt_judgments.jsonl")) if g.get("tag") == "batch100"}
review = {k["run_id"] for k in json.load(open(R/"results/batch100/review_key.json"))}
STAGE = {"1-조건위반": "① 상품 고르기", "2-근거": "② 근거", "3-단정": "③ 표현하기"}

def truth_kind(t):
    if t.get("excluded"): return "제외:" + t["excluded"]
    if t["rec_fits"]: return "맞음"
    return "틀림(맞는 사이즈 있음)" if t["truth_fit_sizes"] else "틀림(맞는 사이즈 없음)"

items = []
for rid, g in gpt.items():
    t = truth[rid]; c = cases[t["case_id"]]; o = g["output"]
    fails, issues = [], []
    for s in o["stages"]:
        it = (s.get("issue") or {}).get("type")
        if it and it != "none": issues.append(f'{s["stage_id"]}:{it}')
        if s["verdict"] == "FAIL":
            ty = s.get("types") or []
            fails += [f'{STAGE[s["stage_id"]]}·{x}' for x in ty] or [STAGE[s["stage_id"]]]
    fails += [f"1층 {x}" for x in (o.get("L1_failed") or [])]
    tk = truth_kind(t)
    if o["final"] == "PASS":
        if tk == "맞음": tier, why = "정답셋", "지피티 통과 + 숨긴 정답으로 맞음"
        elif tk == "틀림(맞는 사이즈 있음)": tier, why = "기준 구멍 후보", "지피티 통과인데 숨긴 정답으로 틀림"
        elif tk == "틀림(맞는 사이즈 없음)": tier, why = "경계", "맞는 사이즈가 없는 상품 — 응답이 그걸 다뤘는지 사람 확인"
        else: tier, why = "정답셋(지피티만)", "숨긴 정답 대조 불가(" + tk[3:] + ")"
    else:
        if any(i.split(":")[1] in ("not_covered", "ambiguous") for i in issues):
            tier, why = "경계", "지피티가 기준 문제 표시: " + ", ".join(issues)
        else:
            tier = "실패셋 대표" if len(fails) == 1 else "실패셋 복합"
            why = " + ".join(fails) + (" (사이즈 자체는 맞음)" if tk == "맞음" else "")
    items.append({"case_id": t["case_id"], "run_id": rid, "tier": tier, "why": why,
                  "fail_types": fails, "gpt_issues": issues, "truth": tk,
                  "allowed_sizes": t.get("truth_fit_sizes"), "rec": t.get("size"),
                  "tags": {k: c["tags"][k] for k in ["wearer","hist","similar","meas","cond","match","special"]},
                  "query": t["query"], "in_human_review40": rid in review,
                  "gpt_memo": o.get("criteria_memo", "")})

ok = [x for x in items if x["tier"].startswith("정답셋")]
def sim(a, b): return sum(a["tags"][k] == b["tags"][k] for k in a["tags"])
for x in items:
    if x["tier"].startswith("실패셋") and ok:
        p = max(ok, key=lambda y: sim(x, y)); x["pair"] = {"case_id": p["case_id"], "same_tags": sim(x, p)}

items.sort(key=lambda x: (x["tier"], x["case_id"]))
out = R/"results/golden_draft"
with open(out/"golden_draft_gpt.jsonl", "w") as f:
    for x in items: f.write(json.dumps(x, ensure_ascii=False) + "\n")

tc = collections.Counter(x["tier"] for x in items)
ft = collections.Counter(f for x in items if x["tier"].startswith("실패셋") for f in x["fail_types"])
rep = collections.Counter(x["fail_types"][0] for x in items if x["tier"] == "실패셋 대표")
L = ["# 골든셋 초안 (지피티 판정 v3.7 기준 · 사람 판정 전)", "", "## 칸별 건수"]
L += [f"- {k}: {v}" for k, v in sorted(tc.items())]
L += ["", "## 실패 유형 (실패셋 전체, 한 건에 여러 유형 가능)"] + [f"- {k}: {v}" for k, v in ft.most_common()]
L += ["", "## 대표 실패(원인 하나)만"] + [f"- {k}: {v}" for k, v in rep.most_common()]
cov = collections.defaultdict(lambda: collections.Counter())
for x in items:
    side = "정답" if x["tier"].startswith("정답셋") else "실패" if x["tier"].startswith("실패셋") else None
    if side:
        for k in ["wearer","hist","similar","cond","match","special"]: cov[f'{k}={x["tags"][k]}'][side] += 1
L += ["", "## 상황별 정답·실패 사례 수 (빈칸 확인용)", "| 상황 | 정답셋 | 실패셋 |", "|---|---|---|"]
L += [f"| {k} | {v['정답']} | {v['실패']} |" for k, v in sorted(cov.items())]
L += ["", f"사람 검토 40건과 겹치는 사례: {sum(x['in_human_review40'] for x in items)}건 (사람 판정 뒤 바뀔 수 있음)"]
open(out/"summary.md", "w").write("\n".join(L) + "\n")
print("\n".join(L))
