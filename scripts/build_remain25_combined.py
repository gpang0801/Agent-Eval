"""남은 25건의 사람 판정, 지피티 판정, 나중 의견을 HTML 하나로 모은다.

  python3 scripts/build_remain25_combined.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "batch100" / "판정_남은25_종합.html"
OUT_JSON = ROOT / "results" / "batch100" / "판정_남은25_종합.json"
HUMAN = Path("/Users/jiseong/Downloads/batch100_human_labels_남은25.jsonl")
NOTES = Path("/Users/jiseong/Downloads/batch100_40건_의견.jsonl")
STAGES = ("1-조건위반", "2-근거", "3-단정")
NAMES = {"1-조건위반": "① 상품 고르기", "2-근거": "② 근거", "3-단정": "③ 표현하기"}
SIDE_KO = {"gpt": "지피티가 맞음", "human": "사람이 맞음", "neither": "단계마다 다름", "": "쪽을 고르지 않음"}


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    humans = load_jsonl(HUMAN)
    notes = {row["case_id"]: row for row in load_jsonl(NOTES)}
    gpt = {}
    for row in load_jsonl(ROOT / "labels" / "judge" / "gpt_judgments.jsonl"):
        if row.get("tag") == "batch100" and row.get("criteria_version") == "v3.7":
            gpt[row["run_id"]] = row
    cases = {row["case_id"]: row for row in load_jsonl(ROOT / "cases" / "batch100" / "batch100_v1.jsonl")}

    cards = []
    for human in humans:
        judge = gpt[human["run_id"]]["output"]
        stages_g = {s["stage_id"]: s for s in judge["stages"]}
        final_diff = human["final"] != judge["final"]
        stage_diff = any(human["stages"].get(sid) != stages_g[sid]["verdict"] for sid in STAGES)
        if final_diff:
            group = "최종이 다름"
        elif stage_diff:
            group = "최종은 같고 단계가 다름"
        else:
            group = "판정이 같음"
        note = notes.get(human["case_id"]) or {}
        trace = json.loads((ROOT / "runs" / "batch100" / f"{human['run_id']}.json").read_text(encoding="utf-8"))
        cards.append({
            "case_id": human["case_id"],
            "query": (cases.get(human["case_id"]) or {}).get("query") or "",
            "purpose": (cases.get(human["case_id"]) or {}).get("purpose") or "",
            "group": group,
            "human_final": human["final"],
            "gpt_final": judge["final"],
            "memo": human.get("criteria_memo") or "",
            "side": note.get("side") or "",
            "side_ko": SIDE_KO.get(note.get("side") or "", "의견 없음"),
            "note": note.get("note") or "",
            "message": ((trace.get("final") or {}).get("message")) or "",
            "recs": ((trace.get("final") or {}).get("recommendations")) or [],
            "stages": [
                {
                    "name": NAMES[sid],
                    "human": human["stages"].get(sid),
                    "human_reason": (human.get("reasons") or {}).get(sid) or "",
                    "human_types": ((human.get("types") or {}).get("2-근거") or []) if sid == "2-근거" else [],
                    "gpt": stages_g[sid]["verdict"],
                    "gpt_types": stages_g[sid].get("types") or [],
                    "critique": stages_g[sid].get("critique") or "",
                    "diff": human["stages"].get(sid) != stages_g[sid]["verdict"],
                }
                for sid in STAGES
            ],
        })
    order = {"최종이 다름": 0, "최종은 같고 단계가 다름": 1, "판정이 같음": 2}
    cards.sort(key=lambda c: (order[c["group"]], c["case_id"]))
    payload = {"cards": cards}
    OUT.write_text(TEMPLATE.replace("/*DATA*/", json.dumps(payload, ensure_ascii=False)), encoding="utf-8")
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(len(cards), OUT_JSON)


TEMPLATE = r"""<!doctype html>
<meta charset="utf-8">
<title>남은 25건 종합</title>
<style>
:root{--bg:#f4f5f7;--surface:#fff;--sunk:#eceef2;--line:#d8dce3;--ink:#18202c;--muted:#5b6575;--accent:#2f56c9;--accent-soft:#e6ecfb;--pass:#1d7f49;--pass-soft:#e2f3e9;--fail:#bf3a28;--fail-soft:#fbe7e3;--sans:"Apple SD Gothic Neo",sans-serif}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:14px;line-height:1.55}
header{position:sticky;top:0;background:var(--surface);border-bottom:1px solid var(--line);padding:10px 16px}
header h1{font-size:16px;margin:0} header p{margin:4px 0 0;color:var(--muted);font-size:12.5px}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);gap:18px;max-width:1100px;margin:0 auto;padding:16px}
nav{position:sticky;top:72px;max-height:calc(100vh - 88px);overflow:auto}
.grp{font-size:12px;font-weight:700;color:var(--muted);margin:12px 0 4px}
button.idx{display:block;width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:6px;padding:6px 8px;cursor:pointer;font:inherit}
button.idx.on{background:var(--accent-soft);border-color:var(--accent)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:12px}
.query,.answer{background:var(--sunk);border-radius:8px;padding:12px 14px;white-space:pre-wrap}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.pill{display:inline-block;font-size:12px;font-weight:700;border-radius:999px;padding:1px 8px}
.pill.PASS{background:var(--pass-soft);color:var(--pass)} .pill.FAIL{background:var(--fail-soft);color:var(--fail)} .pill.NA{background:var(--sunk)}
.diff{outline:1px solid var(--fail)}
.note{background:#fbf1d9;border-radius:8px;padding:10px 12px}
.muted{color:var(--muted);font-size:12.5px}
</style>
<header>
  <h1>남은 25건 종합</h1>
  <p id="sum"></p>
</header>
<div class="layout"><nav id="nav"></nav><main id="main"></main></div>
<script id="seed" type="application/json">/*DATA*/</script>
<script>
const cards = JSON.parse(document.getElementById('seed').textContent).cards;
let cur = cards[0].case_id;
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const pill = v => `<span class="pill ${esc(v)}">${v === 'PASS' ? '통과' : v === 'FAIL' ? '실패' : v === 'NA' ? '해당 없음' : '-'}</span>`;
const n = g => cards.filter(c => c.group === g).length;
document.getElementById('sum').textContent =
  `최종이 다름 ${n('최종이 다름')} · 최종은 같고 단계가 다름 ${n('최종은 같고 단계가 다름')} · 판정이 같음 ${n('판정이 같음')}`;
function render(){
  const nav = document.getElementById('nav');
  nav.innerHTML = '';
  let last = '';
  cards.forEach(c => {
    if (c.group !== last){ last = c.group; const h = document.createElement('div'); h.className = 'grp'; h.textContent = `${c.group} · 나중 결론`; nav.appendChild(h); }
    const b = document.createElement('button');
    b.className = 'idx' + (c.case_id === cur ? ' on' : '');
    b.textContent = `${c.case_id}  ${c.side_ko}`;
    b.onclick = () => { cur = c.case_id; render(); };
    nav.appendChild(b);
  });
  const c = cards.find(x => x.case_id === cur);
  const stages = c.stages.map(s => `
    <div class="card ${s.diff ? 'diff' : ''}">
      <b>${esc(s.name)}</b> ${s.diff ? '<span class="muted">다름</span>' : '<span class="muted">같음</span>'}
      <div class="row">
        <div><div class="muted">내 판정 ${pill(s.human)} ${(s.human_types||[]).join(' ')}</div><p>${esc(s.human_reason) || '<span class="muted">이유 없음</span>'}</p></div>
        <div><div class="muted">지피티 ${pill(s.gpt)} ${(s.gpt_types||[]).join(' ')}</div><p style="white-space:pre-wrap">${esc(s.critique)}</p></div>
      </div>
    </div>`).join('');
  document.getElementById('main').innerHTML = `
    <section class="card">
      <div class="muted">${esc(c.case_id)} · ${esc(c.purpose)}</div>
      <h2 style="font-size:15px">최종 ${pill(c.human_final)} 나 · ${pill(c.gpt_final)} 지피티</h2>
      <div class="query">${esc(c.query)}</div>
      ${c.memo ? `<p><b>판정할 때 메모</b> ${esc(c.memo)}</p>` : ''}
      <div class="note"><b>나중에 본 결론 · ${esc(c.side_ko)}</b><div>${esc(c.note) || '이 25건 중 갈린 뒤에 따로 적지 않음'}</div></div>
    </section>
    ${stages}
    <section class="card"><h2 style="font-size:15px;margin-top:0">응답</h2>
      <div class="muted">${(c.recs||[]).map(r => esc(r.product_id)+' '+esc(r.size||'사이즈 없음')).join(' · ') || '추천 없음'}</div>
      <div class="answer">${esc(c.message) || '(응답 없음)'}</div>
    </section>`;
}
render();
</script>
"""


if __name__ == "__main__":
    main()
