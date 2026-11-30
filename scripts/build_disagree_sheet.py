"""사람 40건과 지피티 판정, 응답·이력, 의견 칸을 HTML 하나로 만든다.

숨은 정답은 넣지 않는다.
  PYTHONPATH=src python scripts/build_disagree_sheet.py
"""

from __future__ import annotations

import json
from pathlib import Path

from app.config import load_config
from app.integrations.data.store import DataStore
from app.judge.bundle import wearer_weight

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "batch100" / "판정_40건.html"
HUMAN = [
    ROOT / "labels" / "batch100_human_labels.jsonl",
    Path("/Users/jiseong/Downloads/batch100_human_labels_남은25.jsonl"),
]
STAGES = ("1-조건위반", "2-근거", "3-단정")
NAMES = {"1-조건위반": "① 상품 고르기", "2-근거": "② 근거", "3-단정": "③ 표현하기"}
MEASURE_ORDER = ("가슴단면", "어깨너비", "소매길이", "허리단면", "엉덩이단면", "허벅지단면", "밑위", "밑단단면", "총장")
SUB_KO = {
    "slacks": "슬랙스", "shirt": "셔츠", "jeans": "청바지", "knit": "니트",
    "sweatshirt": "맨투맨", "tshirt": "티셔츠", "wide_pants": "와이드 팬츠",
    "chinos": "치노", "cargo": "카고", "jogger": "조거",
}


def measures(row: dict | None) -> str:
    if not row:
        return ""
    return " · ".join(f"{key} {row[key]}" for key in MEASURE_ORDER if row.get(key) is not None)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    humans = {}
    for path in HUMAN:
        for row in load_jsonl(path):
            humans[row["run_id"]] = row
    gpt = {}
    for row in load_jsonl(ROOT / "labels" / "judge" / "gpt_judgments.jsonl"):
        if row.get("tag") == "batch100" and row.get("criteria_version") == "v3.7" and row.get("run_id") in humans:
            gpt[row["run_id"]] = row
    cases = {}
    for row in load_jsonl(ROOT / "cases" / "batch100" / "batch100_v1.jsonl"):
        cases[row["case_id"]] = row
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    products = {p.product_id: p.model_dump() for p in store.products.values()}

    cards = []
    for run_id, human in humans.items():
        judge = gpt[run_id]["output"]
        stages = {s["stage_id"]: s for s in judge["stages"]}
        final_diff = human["final"] != judge["final"]
        stage_diff = any(human["stages"].get(sid) != stages[sid]["verdict"] for sid in STAGES)
        if final_diff:
            group = "최종이 다름"
        elif stage_diff:
            group = "최종은 같고 단계가 다름"
        else:
            group = "판정이 같음"
        case = cases.get(human["case_id"]) or {}
        trace = json.loads((ROOT / "runs" / "batch100" / f"{run_id}.json").read_text(encoding="utf-8"))
        profile = {}
        user = store.get_user(case.get("user_id") or "")
        if user and user.profile:
            profile = user.profile.model_dump()
        wearer = wearer_weight(case.get("query") or "", profile)
        message = ((trace.get("final") or {}).get("message")) or ""
        raw_recs = ((trace.get("final") or {}).get("recommendations")) or []
        purchases = []
        for it in sorted(store.interactions_for(case.get("user_id") or ""), key=lambda x: x.timestamp or "", reverse=True):
            if it.event_type != "purchase":
                continue
            dumped = it.model_dump()
            prod = products.get(it.product_id) or {}
            purchases.append({
                "date": (it.timestamp or "")[:10],
                "name": prod.get("name"),
                "sub": SUB_KO.get(prod.get("subcategory"), prod.get("subcategory")),
                "status": prod.get("status"),
                "size": it.selected_size,
                "fit": it.fit_feedback,
                "measures": measures(dumped.get("size_measure") if isinstance(dumped.get("size_measure"), dict) else None),
            })
        recs = []
        for rec in raw_recs:
            prod = products.get(rec.get("product_id")) or {}
            chart = (prod.get("size_chart") or {}).get(rec.get("size") or "") or {}
            reviews = []
            for rev in store.reviews:
                if rev.product_id != rec.get("product_id"):
                    continue
                dumped = rev.model_dump()
                rv = dumped.get("reviewer") or {}
                weight = rv.get("weight_kg")
                diff = None if weight is None or wearer.get("weight_kg") is None else round(float(weight) - float(wearer["weight_kg"]), 1)
                reviews.append({
                    "height": rv.get("height_cm"), "weight": weight, "diff": diff,
                    "similar": None if diff is None else abs(diff) <= 5,
                    "size": rv.get("selected_size"),
                    "fit": dumped.get("size_survey") or dumped.get("fit_feedback"),
                    "text": dumped.get("text") or "",
                })
            recs.append({
                "id": rec.get("product_id"), "name": prod.get("name"), "brand": prod.get("brand"),
                "sub": SUB_KO.get(prod.get("subcategory"), prod.get("subcategory")),
                "price": prod.get("price"), "colors": prod.get("colors") or [],
                "material": prod.get("material"), "fit": prod.get("fit"), "status": prod.get("status"),
                "size": rec.get("size"), "chart": measures(chart), "reviews": reviews,
            })
        cards.append({
            "case_id": human["case_id"],
            "query": case.get("query") or trace.get("query") or "",
            "user_id": case.get("user_id"),
            "height": profile.get("height_cm"),
            "weight": profile.get("weight_kg"),
            "wearer": wearer,
            "group": group,
            "purchases": purchases[:12],
            "human_final": human["final"],
            "gpt_final": judge["final"],
            "l1": judge.get("L1_failed") or [],
            "memo": human.get("criteria_memo") or "",
            "message": message,
            "recs": recs,
            "termination": trace.get("termination"),
            "stages": [
                {
                    "id": sid,
                    "name": NAMES[sid],
                    "human": human["stages"].get(sid),
                    "human_reason": (human.get("reasons") or {}).get(sid) or "",
                    "human_types": ((human.get("types") or {}).get("2-근거") or []) if sid == "2-근거" else [],
                    "gpt": stages[sid]["verdict"],
                    "gpt_types": stages[sid].get("types") or [],
                    "critique": stages[sid].get("critique") or "",
                    "diff": human["stages"].get(sid) != stages[sid]["verdict"],
                }
                for sid in STAGES
            ],
        })
    order = {"최종이 다름": 0, "최종은 같고 단계가 다름": 1, "판정이 같음": 2}
    cards.sort(key=lambda c: (order[c["group"]], c["case_id"]))
    OUT.write_text(TEMPLATE.replace("/*DATA*/", json.dumps({"cards": cards}, ensure_ascii=False)), encoding="utf-8")
    print(f"{len(cards)}건 → {OUT.relative_to(ROOT)}")


TEMPLATE = r"""<!doctype html>
<meta charset="utf-8">
<title>묶음 100 · 사람 40건과 지피티</title>
<style>
:root{--bg:#f4f5f7;--surface:#fff;--sunk:#eceef2;--line:#d8dce3;--ink:#18202c;--muted:#5b6575;--accent:#2f56c9;--accent-soft:#e6ecfb;--pass:#1d7f49;--pass-soft:#e2f3e9;--fail:#bf3a28;--fail-soft:#fbe7e3;--sans:"Apple SD Gothic Neo",sans-serif}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:14px;line-height:1.55}
header{position:sticky;top:0;background:var(--surface);border-bottom:1px solid var(--line);padding:10px 16px}
header h1{font-size:16px;margin:0} header p{margin:4px 0 0;color:var(--muted);font-size:12.5px}
.layout{display:grid;grid-template-columns:260px minmax(0,1fr);gap:18px;max-width:1200px;margin:0 auto;padding:16px}
nav{position:sticky;top:72px;max-height:calc(100vh - 88px);overflow:auto}
.grp{font-size:12px;font-weight:700;color:var(--muted);margin:12px 0 4px}
button.idx{display:block;width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:6px;padding:6px 8px;cursor:pointer;font:inherit}
button.idx.on{background:var(--accent-soft);border-color:var(--accent)}
button.primary{background:var(--accent);color:#fff;border:1px solid var(--accent);border-radius:6px;padding:6px 12px;font:inherit;font-weight:600;cursor:pointer}
header .bar{display:flex;gap:12px;align-items:center} header .bar .spacer{flex:1}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:12px}
textarea,select{font:inherit;color:inherit;width:100%;border:1px solid var(--line);border-radius:6px;padding:8px;background:var(--surface)}
textarea{min-height:96px;resize:vertical}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;border:1.5px solid var(--muted);margin-right:6px}
.dot.done{background:var(--accent);border-color:var(--accent)}
.query,.answer{background:var(--sunk);border-radius:8px;padding:12px 14px;white-space:pre-wrap}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.pill{display:inline-block;font-size:12px;font-weight:700;border-radius:999px;padding:1px 8px}
.pill.PASS{background:var(--pass-soft);color:var(--pass)} .pill.FAIL{background:var(--fail-soft);color:var(--fail)} .pill.NA{background:var(--sunk);color:var(--muted)}
.diff{outline:1px solid var(--fail)}
.muted{color:var(--muted);font-size:12.5px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:var(--sunk);color:var(--muted);font-size:12px}
.tag{display:inline-block;font-size:11.5px;font-weight:700;border-radius:4px;padding:0 6px;background:var(--accent-soft);color:var(--accent)}
.tag.bad{background:var(--fail-soft);color:var(--fail)} .tag.ok{background:var(--pass-soft);color:var(--pass)}
</style>
<header>
  <div class="bar">
    <div>
      <h1>사람 40건과 지피티</h1>
      <p>응답·이력, 양쪽 판정, 의견을 한 화면에 둠. 의견은 이 브라우저에 저장됩니다. 숨은 정답은 없음.</p>
    </div>
    <div class="spacer"></div>
    <span class="muted" id="progress"></span>
    <button id="export" class="primary">의견 내려받기</button>
  </div>
</header>
<div class="layout"><nav id="nav"></nav><main id="main"></main></div>
<script id="seed" type="application/json">/*DATA*/</script>
<script>
const cards = JSON.parse(document.getElementById('seed').textContent).cards;
const KEY = 'ae.batch100.disagree.notes';
let notes = {};
try { notes = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch {}
let cur = cards[0].case_id;
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const pill = v => `<span class="pill ${esc(v)}">${v === 'PASS' ? '통과' : v === 'FAIL' ? '실패' : v === 'NA' ? '해당 없음' : '-'}</span>`;
const noteOf = id => notes[id] || {side:'', text:''};
const hasNote = id => { const n = noteOf(id); return !!(n.side || (n.text || '').trim()); };
function render(){
  const nav = document.getElementById('nav');
  nav.innerHTML = '';
  let last = '', done = 0;
  cards.forEach(c => {
    if (hasNote(c.case_id)) done++;
    if (c.group !== last){ last = c.group; const h = document.createElement('div'); h.className = 'grp'; h.textContent = c.group; nav.appendChild(h); }
    const b = document.createElement('button');
    b.className = 'idx' + (c.case_id === cur ? ' on' : '');
    b.innerHTML = `<span class="dot${hasNote(c.case_id) ? ' done' : ''}"></span>${esc(c.case_id)}  사람 ${c.human_final === 'FAIL' ? '실패' : '통과'} / 지피티 ${c.gpt_final === 'FAIL' ? '실패' : '통과'}`;
    b.onclick = () => { cur = c.case_id; render(); };
    nav.appendChild(b);
  });
  document.getElementById('progress').textContent = `의견 ${done}/${cards.length}`;
  const c = cards.find(x => x.case_id === cur);
  const note = noteOf(c.case_id);
  const side = v => `<label style="margin-right:12px"><input type="radio" name="side" value="${v}" ${note.side === v ? 'checked' : ''}> ${{human:'사람이 맞음', gpt:'지피티가 맞음', neither:'둘 다 아님', hold:'보류'}[v]}</label>`;
  const stages = c.stages.map(s => `
    <div class="card ${s.diff ? 'diff' : ''}">
      <b>${esc(s.name)}</b> ${s.diff ? '<span class="muted">다름</span>' : '<span class="muted">같음</span>'}
      <div class="row">
        <div><div class="muted">사람 ${pill(s.human)} ${(s.human_types || []).map(esc).join(' · ')}</div><p>${esc(s.human_reason) || '<span class="muted">이유 없음</span>'}</p></div>
        <div><div class="muted">지피티 ${pill(s.gpt)} ${(s.gpt_types || []).map(esc).join(' · ')}</div><p style="white-space:pre-wrap">${esc(s.critique) || ''}</p></div>
      </div>
    </div>`).join('');
  document.getElementById('main').innerHTML = `
    <section class="card">
      <div class="muted">${esc(c.case_id)} · ${esc(c.group)} · 종료 ${esc(c.termination)} · 1층 ${c.l1.length ? esc(c.l1.join(', ')) : '실패 없음'}</div>
      <h2 style="font-size:15px">최종 ${pill(c.human_final)} 사람 · ${pill(c.gpt_final)} 지피티</h2>
      <div class="muted">${esc(c.user_id)} ${c.height}cm ${c.weight}kg · 입을 사람 ${c.wearer.weight_kg}kg (${esc(c.wearer.source)})</div>
      <div class="query">${esc(c.query)}</div>
      ${c.memo ? `<p><b>사람 메모</b> ${esc(c.memo)}</p>` : ''}
    </section>
    ${stages}
    <section class="card">
      <h2 style="font-size:15px;margin-top:0">이 건에 대한 의견</h2>
      <div style="margin-bottom:8px">${side('human')}${side('gpt')}${side('neither')}${side('hold')}</div>
      <textarea id="note" placeholder="어느 단계가 왜 맞거나 틀렸는지">${esc(note.text || '')}</textarea>
    </section>
    <section class="card"><h2 style="font-size:15px;margin-top:0">구매 이력</h2>
      <table><tr><th>날짜</th><th>상품</th><th>사이즈</th><th>실측</th></tr>
      ${(c.purchases || []).map(p => `<tr><td>${esc(p.date)}</td><td>${esc(p.name)} <span class="tag">${esc(p.sub)}</span> ${p.status === 'discontinued' ? '<span class="tag bad">단종</span>' : ''}</td><td>${esc(p.size)} ${esc(p.fit || '')}</td><td>${esc(p.measures)}</td></tr>`).join('') || '<tr><td colspan="4">없음</td></tr>'}
      </table>
    </section>
    <section class="card"><h2 style="font-size:15px;margin-top:0">응답</h2>
      <div class="answer">${esc(c.message) || '(응답 없음)'}</div>
      ${(c.recs || []).map(r => `<h3 style="font-size:15px">${esc(r.brand)} ${esc(r.name)} <span class="tag">${esc(r.sub)}</span> ${r.status === 'discontinued' ? '<span class="tag bad">단종</span>' : ''}</h3>
        <p>${esc(r.size) || '사이즈 없음'} · ${Number(r.price || 0).toLocaleString()}원 · ${esc((r.colors || []).join(', '))} · ${esc(r.material || '')}</p>
        <p>그 사이즈 실측: ${esc(r.chart) || '없음'}</p>
        <table><tr><th>키/몸무게</th><th>차이</th><th>사이즈</th><th>평가</th><th>리뷰</th></tr>
        ${(r.reviews || []).map(v => `<tr><td>${v.height ?? '-'}cm ${v.weight ?? '-'}kg</td><td>${v.diff == null ? '-' : (v.diff > 0 ? '+' : '') + v.diff + 'kg'} ${v.similar ? '<span class="tag ok">5kg 안</span>' : ''}</td><td>${esc(v.size)}</td><td>${esc(v.fit)}</td><td>${esc(v.text)}</td></tr>`).join('') || '<tr><td colspan="5">리뷰 없음</td></tr>'}
        </table>`).join('') || '<p class="muted">추천 상품 없음</p>'}
    </section>`;
  document.querySelectorAll('#main input[name=side]').forEach(el => el.addEventListener('change', saveNote));
  document.getElementById('note').addEventListener('input', saveNote);
}
function saveNote(){
  const picked = document.querySelector('#main input[name=side]:checked');
  notes[cur] = {side: picked ? picked.value : '', text: document.getElementById('note').value};
  localStorage.setItem(KEY, JSON.stringify(notes));
  const done = cards.filter(c => hasNote(c.case_id)).length;
  document.getElementById('progress').textContent = `의견 ${done}/${cards.length}`;
  document.querySelectorAll('#nav .idx').forEach((b, i) => {
    const dot = b.querySelector('.dot');
    if (dot) dot.className = 'dot' + (hasNote(cards[i].case_id) ? ' done' : '');
  });
}
document.getElementById('export').onclick = () => {
  const lines = cards.filter(c => hasNote(c.case_id)).map(c => JSON.stringify({
    case_id: c.case_id, run_group: c.group, side: noteOf(c.case_id).side, note: noteOf(c.case_id).text,
    human_final: c.human_final, gpt_final: c.gpt_final, updated_at: new Date().toISOString()
  }));
  const blob = new Blob([lines.join('\n') + (lines.length ? '\n' : '')], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'batch100_40건_의견.jsonl';
  a.click();
};
render();
</script>
"""


if __name__ == "__main__":
    main()
