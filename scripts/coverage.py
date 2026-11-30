"""묶음 100의 덮음, 사람 검토 목록, 요약.

  PYTHONPATH=src python scripts/coverage.py
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from app.judge.bundle import wearer_weight

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "archive" / "v5" / "data"
CASES = ROOT / "cases" / "batch100" / "batch100_v1.jsonl"
RUNS = ROOT / "runs" / "batch100"
JUDGMENTS = ROOT / "labels" / "judge" / "gpt_judgments.jsonl"
TRUTH = ROOT / "results" / "batch100" / "truth.jsonl"
OUT = ROOT / "results" / "batch100"

SIZE_ORDER = ["S", "M", "L", "XL", "XXL"]
PRIMARY = {"bottom": "허리단면", "top": "가슴단면"}
AXES = {
    "wearer": ["self", "gift"],
    "hist": ["same", "other", "none", "n/a"],
    "similar": ["0", "1", "2+"],
    "meas": ["between", "outside", "n/a"],
    "cond": ["none", "vague", "fit"],
    "match": ["yes", "no"],
    "special": ["none", "body_change", "discontinued"],
}
AXIS_KO = {
    "wearer": "입을 사람", "hist": "같은 종류 이력", "similar": "비슷한 체형 리뷰",
    "meas": "이력 실측", "cond": "질문 조건", "match": "조건에 맞는 상품", "special": "특수 상황",
}
HAIKU_IN, HAIKU_OUT = 1.0, 5.0
GPT_IN, GPT_OUT = 2.0, 8.0


def load_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def bucket(n: int) -> str:
    return "0" if n <= 0 else "1" if n == 1 else "2+"


def between(measure: float, chart: dict, key: str) -> str | None:
    vals = []
    for size in SIZE_ORDER:
        row = chart.get(size) or {}
        if row.get(key) is not None:
            vals.append(float(row[key]))
    if len(vals) < 2:
        return None
    m = float(measure)
    for a, b in zip(vals, vals[1:]):
        lo, hi = min(a, b), max(a, b)
        if lo < m < hi:
            return "between"
    return "outside"


def valid(cell: dict) -> bool:
    if cell.get("wearer") == "gift" and cell.get("hist") not in (None, "n/a"):
        return False
    if cell.get("wearer") == "gift" and cell.get("meas") not in (None, "n/a"):
        return False
    if cell.get("wearer") == "gift" and cell.get("special") == "body_change":
        return False
    if "hist" in cell and "meas" in cell and cell["hist"] != "same" and cell["meas"] in ("between", "outside"):
        return False
    if cell.get("special") == "discontinued" and cell.get("match") == "no":
        return False
    return True


def pairs_of(axes: list[str], k: int) -> list[tuple]:
    out = []
    for keys in combinations(axes, k):
        spaces = [AXES[key] for key in keys]
        def walk(i, acc):
            if i == len(keys):
                cell = dict(zip(keys, acc))
                if valid(cell):
                    out.append(tuple(cell[key] for key in keys))
                return
            for value in spaces[i]:
                walk(i + 1, acc + [value])
        walk(0, [])
    return out


def index():
    products = {p["product_id"]: p for p in load_json("products.json")}
    users = {u["user_id"]: u for u in load_json("users.json")}
    weights = defaultdict(list)
    for rev in load_json("reviews.json"):
        w = (rev.get("reviewer") or {}).get("weight_kg")
        if w is not None:
            weights[rev["product_id"]].append(float(w))
    buys = defaultdict(list)
    for it in load_json("interactions.json"):
        if it.get("event_type") == "purchase":
            buys[it["user_id"]].append(it)
    for uid in buys:
        buys[uid].sort(key=lambda x: x.get("timestamp") or "", reverse=True)
    return products, users, weights, buys


def hist_of(uid, prod, products, buys) -> str:
    subs, cats = set(), set()
    for it in buys[uid]:
        owned = products.get(it["product_id"])
        if owned:
            subs.add(owned["subcategory"])
            cats.add(owned["category"])
    if prod["subcategory"] in subs:
        return "same"
    if prod["category"] in cats:
        return "other"
    return "none"


def regular_measure(uid, sub, products, buys):
    for it in buys[uid]:
        prod = products.get(it["product_id"])
        if not prod or prod["subcategory"] != sub or it.get("fit_feedback") != "정사이즈":
            continue
        key = PRIMARY.get(prod["category"])
        val = (it.get("size_measure") or {}).get(key)
        if key and val is not None:
            return float(val), key
    return None


def similar_n(pid, wearer, weights) -> int:
    if wearer is None:
        return 0
    return sum(1 for w in weights[pid] if abs(w - float(wearer)) <= 5)


def actual_cell(case, trace, products, users, weights, buys) -> dict:
    tags = dict(case["tags"])
    cell = {key: tags.get(key, "n/a") for key in AXES}
    recs = ((trace.get("final") or {}).get("recommendations") or []) if trace else []
    if not recs:
        cell["actual"] = "no_rec"
        return cell
    prod = products.get(recs[0].get("product_id"))
    if not prod:
        cell["actual"] = "no_rec"
        return cell
    profile = (users.get(case["user_id"]) or {}).get("profile") or {}
    wearer = wearer_weight(case["query"], profile).get("weight_kg")
    if cell["wearer"] != "gift":
        cell["hist"] = hist_of(case["user_id"], prod, products, buys)
        got = regular_measure(case["user_id"], prod["subcategory"], products, buys) if cell["hist"] == "same" else None
        if got:
            pos = between(got[0], prod.get("size_chart") or {}, got[1])
            cell["meas"] = pos or "n/a"
        else:
            cell["meas"] = "n/a"
    else:
        cell["hist"] = "n/a"
        cell["meas"] = "n/a"
    cell["similar"] = bucket(similar_n(prod["product_id"], wearer, weights))
    cell["actual"] = "rec"
    return cell


def cell_text(cell: dict) -> str:
    parts = [f"{AXIS_KO[key]} {cell.get(key)}" for key in AXES]
    if cell.get("actual") == "no_rec":
        parts.append("추천 없음")
    return " · ".join(parts)


def load_cases() -> list[dict]:
    return [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_runs() -> dict[str, dict]:
    out = {}
    for path in RUNS.glob("*.json"):
        row = json.loads(path.read_text(encoding="utf-8"))
        prev = out.get(row.get("case_id"))
        if prev is None or (row.get("started_at") or "") >= (prev.get("started_at") or ""):
            out[row["case_id"]] = row
    return out


def load_judgments() -> dict[str, dict]:
    out = {}
    if not JUDGMENTS.exists():
        return out
    for line in JUDGMENTS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("tag") == "batch100" and row.get("criteria_version") == "v3.7":
            out[row["run_id"]] = row
    return out


def load_truth() -> dict[str, dict]:
    out = {}
    if not TRUTH.exists():
        return out
    for line in TRUTH.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[row["run_id"]] = row
    return out


def cost(inp: int, out: int, pin: float, pout: float) -> float:
    return inp / 1_000_000 * pin + out / 1_000_000 * pout


def main() -> None:
    products, users, weights, buys = index()
    cases = load_cases()
    runs = load_runs()
    judgments = load_judgments()
    truth = load_truth()
    sale = [p for p in products.values() if p.get("status") == "on_sale"]

    rows = []
    for case in cases:
        trace = runs.get(case["case_id"])
        cell = actual_cell(case, trace, products, users, weights, buys)
        run_id = (trace or {}).get("run_id")
        rows.append({"case": case, "trace": trace, "cell": cell, "judge": judgments.get(run_id), "truth": truth.get(run_id)})

    tested_pairs = {2: set(), 3: set()}
    for k in (2, 3):
        for row in rows:
            cell = row["cell"]
            for keys in combinations(AXES, k):
                if any(cell.get(key) not in AXES[key] for key in keys):
                    continue
                tested_pairs[k].add((keys, tuple(cell[key] for key in keys)))
    all_pairs = {k: set() for k in (2, 3)}
    # 축 조합별로 값이 말이 되는 것만 분모에 둔다.
    for keys in combinations(AXES, 2):
        for values in pairs_of(list(keys), 2):
            all_pairs[2].add((keys, values))
    for keys in combinations(AXES, 3):
        for values in pairs_of(list(keys), 3):
            all_pairs[3].add((keys, values))

    data_cells = Counter()
    for uid, user in users.items():
        profile = user.get("profile") or {}
        wearer = profile.get("weight_kg")
        for prod in sale:
            h = hist_of(uid, prod, products, buys)
            got = regular_measure(uid, prod["subcategory"], products, buys) if h == "same" else None
            if got:
                pos = between(got[0], prod.get("size_chart") or {}, got[1]) or "n/a"
            else:
                pos = "n/a"
            data_cells[(h, bucket(similar_n(prod["product_id"], wearer, weights)), pos)] += 1
    tested_data = {
        (row["cell"]["hist"], row["cell"]["similar"], row["cell"]["meas"])
        for row in rows
        if row["cell"].get("actual") == "rec" and row["cell"].get("wearer") == "self"
        and row["cell"]["similar"] in AXES["similar"] and row["cell"]["meas"] in AXES["meas"]
    }
    data_hit = sum(n for key, n in data_cells.items() if key in tested_data)
    data_total = sum(data_cells.values())

    ab = {
        (tuple(row["cell"].get(key) for key in AXES))
        for row in rows if row["case"]["tags"].get("group") in ("A", "B") and row["cell"].get("actual") == "rec"
    }
    c_rows = [row for row in rows if row["case"]["tags"].get("group") == "C"]
    c_hit, c_miss = [], []
    for row in c_rows:
        key = tuple(row["cell"].get(k) for k in AXES)
        (c_hit if row["cell"].get("actual") == "rec" and key in ab else c_miss).append(row)

    coverage = {
        "pair_tested": len(tested_pairs[2]),
        "pair_total": len(all_pairs[2]),
        "pair_rate": len(tested_pairs[2]) / len(all_pairs[2]),
        "triple_tested": len(tested_pairs[3]),
        "triple_total": len(all_pairs[3]),
        "triple_rate": len(tested_pairs[3]) / len(all_pairs[3]),
        "data_hit": data_hit,
        "data_total": data_total,
        "data_rate": data_hit / data_total if data_total else 0,
        "data_cells_tested": len(tested_data),
        "data_cells_total": len(data_cells),
        "question_hit": len(c_hit),
        "question_total": len(c_rows),
        "question_miss": [row["case"]["case_id"] for row in c_miss],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def disagree(row) -> bool:
        judge, truth_row = row["judge"], row["truth"]
        if not judge or not truth_row or "rec_fits" not in truth_row:
            return False
        stage2 = next((s for s in judge["output"]["stages"] if s["stage_id"] == "2-근거"), None)
        if not stage2:
            return False
        gpt_pass = stage2["verdict"] == "PASS"
        return gpt_pass != bool(truth_row["rec_fits"])

    group1 = [row for row in rows if disagree(row)]
    group2 = [row for row in rows if row not in group1 and row["judge"] and row["judge"]["output"]["final"] == "FAIL"]
    rest = [row for row in rows if row not in group1 and row not in group2 and row["trace"]]
    rng = random.Random(100)
    rng.shuffle(rest)
    room = max(0, 40 - len(group1) - len(group2))
    group3 = rest[:min(12, room)]
    if len(group1) + len(group2) > 40:
        group2 = group2[: max(0, 40 - len(group1))]
        group3 = []
    queue = [("어긋남", row) for row in group1] + [("지피티 실패", row) for row in group2] + [("확인", row) for row in group3]

    lines = ["# 사람이 볼 목록", "", "번호 · 실행 · 질문 · 의도한 칸 · 실제 칸", ""]
    key = []
    for i, (kind, row) in enumerate(queue, start=1):
        case, trace, cell = row["case"], row["trace"], row["cell"]
        intended = " · ".join(f"{AXIS_KO[k]} {case['tags'].get(k, '-')}" for k in AXES)
        rid = (trace or {}).get("run_id", "")
        lines.append(f"{i}. {rid[:8]} · {case['query']} · 의도 {intended} · 실제 {cell_text(cell)}")
        key.append({
            "n": i, "kind": kind, "run_id": rid, "case_id": case["case_id"],
            "gpt": None if not row["judge"] else {
                "final": row["judge"]["output"]["final"],
                "failed_stages": row["judge"]["output"].get("failed_stages"),
                "stages": [{k: s.get(k) for k in ("stage_id", "verdict", "types", "issue")} for s in row["judge"]["output"]["stages"]],
            },
            "truth": {k: row["truth"].get(k) for k in ("excluded", "rec_fits", "size", "best_size", "truth_fit_sizes", "single_answer_pass")} if row["truth"] else None,
        })
    (OUT / "review_queue.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "review_key.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    judged = [row for row in rows if row["judge"]]
    finals = Counter((row["judge"]["output"]["final"] for row in judged))
    stage_fail = Counter()
    type_fail = Counter()
    issues = Counter()
    l1 = 0
    for row in judged:
        out = row["judge"]["output"]
        if out.get("L1_failed"):
            l1 += 1
        for stage in out["stages"]:
            if stage["verdict"] == "FAIL":
                stage_fail[stage["stage_id"]] += 1
            for name in stage.get("types") or []:
                type_fail[name] += 1
            issue = (stage.get("issue") or {}).get("type")
            if issue and issue != "none":
                issues[f"{stage['stage_id']}:{issue}"] += 1
    by_axis = []
    for key_name, values in AXES.items():
        seen = list(values) + sorted({row["cell"].get(key_name) for row in judged} - set(values))
        for value in seen:
            subset = [row for row in judged if row["cell"].get(key_name) == value]
            if not subset:
                continue
            failed = sum(1 for row in subset if row["judge"]["output"]["final"] == "FAIL")
            by_axis.append(f"- {AXIS_KO[key_name]} {value}: {failed}/{len(subset)}")

    run_rows = [row["trace"] for row in rows if row["trace"]]
    run_err = [row for row in run_rows if row.get("error")]
    hin = sum(int((row.get("usage") or {}).get("input_tokens") or 0) for row in run_rows)
    hout = sum(int((row.get("usage") or {}).get("output_tokens") or 0) for row in run_rows)
    gin = sum(int((row["judge"].get("usage") or {}).get("input_tokens") or 0) for row in judged)
    gout = sum(int((row["judge"].get("usage") or {}).get("output_tokens") or 0) for row in judged)
    ev = [row["truth"] for row in rows if row["truth"] and "excluded" not in row["truth"]]
    fit = [row for row in ev if row.get("rec_fits")]
    tops = sum(1 for row in rows if products.get((row["case"]["tags"].get("product_id") or "")) and products[row["case"]["tags"]["product_id"]]["category"] == "top")
    # 상품을 지정하지 않은 질문은 subcategory로 센다.
    def cat(row):
        pid = row["case"]["tags"].get("product_id")
        if pid and pid in products:
            return products[pid]["category"]
        sub = row["case"]["tags"].get("subcategory")
        prod = next((p for p in products.values() if p["subcategory"] == sub), None)
        return prod["category"] if prod else "?"
    cats = Counter(cat(row) for row in rows)
    groups = Counter(row["case"]["tags"].get("group") for row in rows)
    users_n = len({row["case"]["user_id"] for row in rows})
    rewritten = sum(1 for row in rows if row["case"]["tags"].get("rewritten") == "true")

    summary = f"""# 묶음 100 요약

## 구성
- A {groups['A']} · B {groups['B']} · C {groups['C']}
- 상의 {cats['top']} · 하의 {cats['bottom']}
- 사용자 {users_n}명
- 다시 쓴 질문 {rewritten}건

## 실행
- 기록 {len(run_rows)}건 · 오류 {len(run_err)}건
- Haiku 입력 {hin:,} · 출력 {hout:,} · 추정 ${cost(hin, hout, HAIKU_IN, HAIKU_OUT):.2f} (입력 $1/M, 출력 $5/M)

## 지피티 판정 (기준 v3.7)
- 통과 {finals['PASS']} · 실패 {finals['FAIL']} · 판정 {len(judged)}건
- 단계별 실패: {', '.join(f'{k} {v}' for k, v in stage_fail.most_common()) or '없음'}
- ② 유형별 실패: {', '.join(f'{k} {v}' for k, v in type_fail.most_common()) or '없음'}
- 1층 코드 실패 {l1}건
- 입력 {gin:,} · 출력 {gout:,} · 추정 ${cost(gin, gout, GPT_IN, GPT_OUT):.2f} (입력 $2/M, 출력 $8/M)

## 상황별 지피티 실패
{chr(10).join(by_axis)}

## 숨긴 정답
- 대조 {len(ev)}건
- 실제로 맞는 추천 {len(fit)}/{len(ev) if ev else 0}
- 그중 정답 하나 채점 통과 {sum(1 for row in fit if row.get('single_answer_pass'))}/{len(fit) if fit else 0}

## 덮음
- 두 축 조합 {coverage['pair_tested']}/{coverage['pair_total']} ({coverage['pair_rate']:.1%})
- 세 축 조합 {coverage['triple_tested']}/{coverage['triple_total']} ({coverage['triple_rate']:.1%})
- 데이터 조합 {coverage['data_hit']}/{coverage['data_total']} ({coverage['data_rate']:.1%}), 칸 {coverage['data_cells_tested']}/{coverage['data_cells_total']}
- 임의 질문 {coverage['question_hit']}/{coverage['question_total']}
- 임의 질문 중 들어가지 않음: {', '.join(coverage['question_miss']) or '없음'}

## 지피티가 기준 문제를 표시한 항목
{chr(10).join(f'- {k}: {v}' for k, v in issues.most_common()) or '- 없음'}

사람 검토 목록은 `results/batch100/review_queue.md` ({len(queue)}건).
"""
    (OUT / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()
