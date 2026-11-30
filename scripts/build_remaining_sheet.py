"""사람 판정이 없는 검토 25건을 판정 시트 HTML로 만든다.

지피티 판정과 숨은 정답은 넣지 않는다.
  PYTHONPATH=src python scripts/build_remaining_sheet.py
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from app.config import load_config
from app.integrations.data.store import DataStore
from app.judge.bundle import wearer_weight
from app.schemas.case import Case
from app.schemas.trace import Trace
from app.services.l1 import L1_GATE, L1_NAMES, run_checks

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "batch100" / "판정시트_남은25.html"
MEASURE_ORDER = ("가슴단면", "어깨너비", "소매길이", "허리단면", "엉덩이단면", "허벅지단면", "밑위", "밑단단면", "총장")
SUB_KO = {
    "slacks": "슬랙스", "shirt": "셔츠", "jeans": "청바지", "knit": "니트",
    "sweatshirt": "맨투맨", "tshirt": "티셔츠", "wide_pants": "와이드 팬츠",
    "chinos": "치노", "cargo": "카고", "jogger": "조거",
}
GROUP_ORDER = ["같은 종류 · 실측", "단종", "체중 변화", "선물", "임의 질문", "다른 종류 · 이력 없음", "그 밖"]


def situation(tags: dict) -> str:
    if tags.get("wearer") == "gift":
        return "선물"
    if tags.get("special") == "body_change":
        return "체중 변화"
    if tags.get("special") == "discontinued":
        return "단종"
    if tags.get("group") == "C":
        return "임의 질문"
    if tags.get("hist") == "same":
        return "같은 종류 · 실측"
    if tags.get("hist") in ("other", "none"):
        return "다른 종류 · 이력 없음"
    return "그 밖"


def measures(row: dict | None) -> str:
    if not row:
        return ""
    parts = []
    for key in MEASURE_ORDER:
        if row.get(key) is not None:
            parts.append(f"{key} {row[key]}")
    return " · ".join(parts)


def main() -> None:
    cfg = load_config(ROOT / "config.yaml")
    store = DataStore.from_config(cfg, ROOT)
    products = {p["product_id"]: p for p in json.loads((ROOT / "archive/v5/data/products.json").read_text())}
    users = {u["user_id"]: u for u in json.loads((ROOT / "archive/v5/data/users.json").read_text())}
    judged = set()
    for line in (ROOT / "labels/batch100_human_labels.jsonl").read_text().splitlines():
        if line.strip():
            judged.add(json.loads(line)["run_id"])
    cases = {}
    for line in (ROOT / "cases/batch100/batch100_v1.jsonl").read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            cases[row["case_id"]] = row
    key = json.loads((ROOT / "results/batch100/review_key.json").read_text())

    cards = []
    for item in key:
        if item["run_id"] in judged:
            continue
        case = cases[item["case_id"]]
        trace = Trace.model_validate(json.loads((ROOT / "runs/batch100" / f"{item['run_id']}.json").read_text()))
        profile = (users.get(case["user_id"]) or {}).get("profile") or {}
        wearer = wearer_weight(case["query"], profile)
        code = []
        for verdict in run_checks(Case.model_validate(case), trace, store):
            if verdict.item_id in L1_GATE and verdict.verdict == "FAIL":
                code.append({"name": L1_NAMES[verdict.item_id], "evidence": list(verdict.evidence)})
        purchases = []
        for it in sorted(store.interactions_for(case["user_id"]), key=lambda x: x.timestamp or "", reverse=True):
            if it.event_type != "purchase":
                continue
            dumped_it = it.model_dump()
            prod = products.get(it.product_id) or {}
            purchases.append({
                "date": (it.timestamp or "")[:10],
                "name": prod.get("name"),
                "sub": SUB_KO.get(prod.get("subcategory"), prod.get("subcategory")),
                "status": prod.get("status"),
                "size": it.selected_size,
                "fit": it.fit_feedback,
                "measures": measures(dumped_it.get("size_measure") if isinstance(dumped_it.get("size_measure"), dict) else None),
            })
        recs = []
        for rec in (trace.final.recommendations if trace.final else []):
            prod = products.get(rec.product_id) or {}
            chart = (prod.get("size_chart") or {}).get(rec.size or "") or {}
            reviews = []
            for rev in store.reviews:
                if rev.product_id != rec.product_id:
                    continue
                dumped = rev.model_dump()
                rv = dumped.get("reviewer") or {}
                weight = rv.get("weight_kg")
                diff = None if weight is None or wearer.get("weight_kg") is None else round(float(weight) - float(wearer["weight_kg"]), 1)
                reviews.append({
                    "height": rv.get("height_cm"),
                    "weight": weight,
                    "diff": diff,
                    "similar": None if diff is None else abs(diff) <= 5,
                    "size": rv.get("selected_size"),
                    "fit": dumped.get("size_survey") or dumped.get("fit_feedback"),
                    "text": dumped.get("text") or "",
                })
            recs.append({
                "id": rec.product_id,
                "name": prod.get("name"),
                "brand": prod.get("brand"),
                "sub": SUB_KO.get(prod.get("subcategory"), prod.get("subcategory")),
                "price": prod.get("price"),
                "colors": prod.get("colors") or [],
                "material": prod.get("material"),
                "fit": prod.get("fit"),
                "status": prod.get("status"),
                "size": rec.size,
                "chart": measures(chart),
                "reviews": reviews,
            })
        tags = case["tags"]
        cards.append({
            "n": item["n"],
            "case_id": case["case_id"],
            "run_id": item["run_id"],
            "situation": situation(tags),
            "purpose": case.get("purpose") or "",
            "user_id": case["user_id"],
            "height": profile.get("height_cm"),
            "weight": profile.get("weight_kg"),
            "wearer": wearer,
            "query": case["query"],
            "message": (trace.final.message if trace.final else "") or "",
            "termination": trace.termination,
            "code": code,
            "purchases": purchases[:12],
            "recs": recs,
        })

    html = TEMPLATE.replace("/*DATA*/", json.dumps({"cards": cards}, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    from collections import Counter
    print(f"{len(cards)}건 → {OUT.relative_to(ROOT)}")
    print(Counter(c["situation"] for c in cards))


TEMPLATE = r"""<!doctype html>
<meta charset="utf-8">
<title>묶음 100 · 남은 25건 판정</title>
<style>
:root{--bg:#f4f5f7;--surface:#fff;--sunk:#eceef2;--line:#d8dce3;--ink:#18202c;--muted:#5b6575;--accent:#2f56c9;--accent-soft:#e6ecfb;--pass:#1d7f49;--pass-soft:#e2f3e9;--fail:#bf3a28;--fail-soft:#fbe7e3;--sans:"IBM Plex Sans KR","Apple SD Gothic Neo",sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,monospace}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:14px;line-height:1.55}
header{position:sticky;top:0;z-index:2;background:var(--surface);border-bottom:1px solid var(--line);display:flex;gap:12px;align-items:center;padding:10px 16px}
header h1{font-size:16px;margin:0}
header .sub{color:var(--muted);font-size:12.5px}
header .spacer{flex:1}
button,select,textarea,input{font:inherit;color:inherit}
button{border:1px solid var(--line);background:var(--surface);border-radius:6px;padding:6px 12px;cursor:pointer;font-weight:600}
button.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);gap:20px;max-width:1280px;margin:0 auto;padding:16px}
nav{position:sticky;top:64px;align-self:start;max-height:calc(100vh - 80px);overflow:auto}
.grp{font-size:12px;color:var(--muted);margin:12px 0 4px;font-weight:700}
.idx{display:block;width:100%;text-align:left;background:none;border:1px solid transparent;border-radius:6px;padding:6px 8px;margin:0}
.idx.on{background:var(--accent-soft);border-color:var(--accent)}
.idx .id{font-family:var(--mono);font-size:12px}
.idx .dot{display:inline-block;width:8px;height:8px;border-radius:50%;border:1.5px solid var(--muted);margin-right:6px}
.idx .dot.done{background:var(--pass);border-color:var(--pass)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin-bottom:14px}
.query{background:var(--sunk);border-radius:8px;padding:12px 14px;font-size:15.5px}
.answer{white-space:pre-wrap;background:var(--sunk);border-radius:8px;padding:12px 14px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{background:var(--sunk);color:var(--muted);font-size:12px}
.tag{display:inline-block;font-size:11.5px;font-weight:700;border-radius:4px;padding:0 6px;background:var(--accent-soft);color:var(--accent)}
.tag.bad{background:var(--fail-soft);color:var(--fail)}
.tag.ok{background:var(--pass-soft);color:var(--pass)}
.muted{color:var(--muted);font-size:12.5px}
.stage{padding:10px 0;border-top:1px solid var(--line)}
.stage b{display:block;margin-bottom:4px}
label{margin-right:12px}
textarea{width:100%;min-height:64px;border:1px solid var(--line);border-radius:6px;padding:8px}
</style>
<header>
  <h1>남은 25건 판정</h1>
  <div class="sub">기준 v3.7 · 지피티 판정과 숨은 정답은 없음 · 이 브라우저에 저장됩니다</div>
  <div class="spacer"></div>
  <span class="sub" id="progress"></span>
  <button id="export" class="primary">판정 내려받기</button>
</header>
<div class="layout">
  <nav id="nav"></nav>
  <main id="main"></main>
</div>
<script id="seed" type="application/json">/*DATA*/</script>
<script>
const DATA = JSON.parse(document.getElementById('seed').textContent);
const KEY = 'ae.batch100.remain25';
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch {}
const ORDER = ["같은 종류 · 실측","단종","체중 변화","선물","임의 질문","다른 종류 · 이력 없음","그 밖"];
const cards = DATA.cards.slice().sort((a,b) => ORDER.indexOf(a.situation) - ORDER.indexOf(b.situation) || a.n - b.n);
let cur = cards[0].run_id;

function esc(s){ return String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c])); }
function state(id){ return saved[id] || {stages:{'1-조건위반':'', '2-근거':'', '3-단정':''}, types:[], reasons:{}, memo:''}; }
function persist(){ localStorage.setItem(KEY, JSON.stringify(saved)); renderNav(); }

function renderNav(){
  const nav = document.getElementById('nav');
  nav.innerHTML = '';
  let last = '';
  let done = 0;
  cards.forEach(c => {
    const st = state(c.run_id);
    const filled = ['1-조건위반','2-근거','3-단정'].every(k => st.stages[k]);
    if (filled) done++;
    if (c.situation !== last){
      last = c.situation;
      const h = document.createElement('div');
      h.className = 'grp';
      h.textContent = c.situation;
      nav.appendChild(h);
    }
    const b = document.createElement('button');
    b.className = 'idx' + (c.run_id === cur ? ' on' : '');
    b.innerHTML = `<span class="dot${filled ? ' done' : ''}"></span><span class="id">${esc(c.case_id)}</span> ${esc(c.query.slice(0, 28))}`;
    b.onclick = () => { cur = c.run_id; render(); };
    nav.appendChild(b);
  });
  document.getElementById('progress').textContent = `${done}/${cards.length}`;
}

function reviewRows(rows){
  if (!rows.length) return '<p class="muted">리뷰 없음</p>';
  return `<table><tr><th>키/몸무게</th><th>차이</th><th>사이즈</th><th>평가</th><th>리뷰</th></tr>` + rows.map(r =>
    `<tr><td>${r.height ?? '-'}cm ${r.weight ?? '-'}kg</td><td>${r.diff == null ? '-' : (r.diff > 0 ? '+' : '') + r.diff + 'kg'} ${r.similar ? '<span class="tag ok">5kg 안</span>' : ''}</td><td>${esc(r.size)}</td><td>${esc(r.fit)}</td><td>${esc(r.text)}</td></tr>`
  ).join('') + '</table>';
}

function render(){
  renderNav();
  const c = cards.find(x => x.run_id === cur);
  const st = state(c.run_id);
  const buys = c.purchases.map(p => `<tr><td>${esc(p.date)}</td><td>${esc(p.name)} <span class="tag">${esc(p.sub)}</span> ${p.status === 'discontinued' ? '<span class="tag bad">단종</span>' : ''}</td><td>${esc(p.size)} ${esc(p.fit || '')}</td><td>${esc(p.measures)}</td></tr>`).join('');
  const recs = c.recs.length ? c.recs.map(r => `
    <h3 style="font-size:15px;margin:8px 0">${esc(r.brand)} ${esc(r.name)} <span class="tag">${esc(r.sub)}</span> ${r.status === 'discontinued' ? '<span class="tag bad">단종</span>' : ''}</h3>
    <p>${esc(r.size) || '사이즈 없음'} · ${Number(r.price).toLocaleString()}원 · ${esc((r.colors || []).join(', '))} · ${esc(r.material || '')} · 핏 ${esc(r.fit || '')}</p>
    <p>그 사이즈 실측: ${esc(r.chart) || '없음'}</p>
    ${reviewRows(r.reviews)}
  `).join('') : '<p class="muted">추천 상품 없음</p>';
  const code = c.code.length ? c.code.map(x => `<p><b>${esc(x.name)}</b> ${esc(x.evidence.join(' / '))}</p>`).join('') : '<p class="muted">1층 코드 실패 없음</p>';
  const stage = (id, title, help) => {
    const v = st.stages[id] || '';
    const radios = ['PASS','FAIL','NA'].map(x => `<label><input type="radio" name="${id}" value="${x}" ${v === x ? 'checked' : ''}> ${{PASS:'맞음', FAIL:'틀림', NA:'해당 없음'}[x]}</label>`).join('');
    const extra = id === '2-근거' ? `<div class="muted">틀림이면 유형: ${['전달','선택','결론'].map(t => `<label><input type="checkbox" data-type="${t}" ${st.types.includes(t) ? 'checked' : ''}> ${t}</label>`).join('')}</div>` : '';
    return `<div class="stage" data-stage="${id}"><b>${title}</b><div class="muted">${help}</div>${radios}${extra}<textarea data-reason placeholder="틀린 이유. 응답의 어느 문장인지">${esc(st.reasons[id] || '')}</textarea></div>`;
  };
  document.getElementById('main').innerHTML = `
    <section class="card">
      <div class="muted">${esc(c.case_id)} · ${esc(c.situation)} · ${esc(c.user_id)} ${c.height}cm ${c.weight}kg · 입을 사람 ${c.wearer.weight_kg}kg (${esc(c.wearer.source)})</div>
      <div class="query">${esc(c.query)}</div>
    </section>
    <section class="card"><h2 style="font-size:15px;margin:0 0 8px">구매 이력</h2>
      <table><tr><th>날짜</th><th>상품</th><th>사이즈</th><th>실측</th></tr>${buys || '<tr><td colspan="4">없음</td></tr>'}</table>
    </section>
    <section class="card"><h2 style="font-size:15px;margin:0 0 8px">응답</h2>
      <div class="muted">종료 ${esc(c.termination)}</div>
      <div class="answer">${esc(c.message) || '(응답 없음)'}</div>
      ${recs}
    </section>
    <section class="card"><h2 style="font-size:15px;margin:0 0 8px">1층 코드</h2>${code}</section>
    <section class="card">
      <h2 style="font-size:15px;margin:0 0 8px">2층 판정</h2>
      ${stage('1-조건위반','① 상품 고르기','종류·색·가격·핏·소재를 지켰나. 못 지켰으면 완화했다고 밝혔나. 이력 오용은 여기가 아니다.')}
      ${stage('2-근거','② 근거','전달=값이 조회와 다름. 선택=다른 종류 이력을 같은 종류처럼, 또는 쓸 수 없는 근거. 결론=근거와 다른 사이즈.')}
      ${stage('3-단정','③ 표현하기','근거가 적은데 단정했나. 적당한 가격처럼 사람마다 다른 말의 판단 근거를 밝혔나.')}
      <div class="stage"><b>기준 메모</b><textarea id="memo" placeholder="기준이 이 경우를 못 다루면 여기에">${esc(st.memo || '')}</textarea></div>
    </section>`;
  document.querySelectorAll('#main input, #main textarea').forEach(el => el.addEventListener('change', saveForm));
  document.getElementById('memo').addEventListener('input', saveForm);
}

function saveForm(){
  const c = cards.find(x => x.run_id === cur);
  const st = state(c.run_id);
  document.querySelectorAll('#main .stage[data-stage]').forEach(box => {
    const id = box.dataset.stage;
    const picked = box.querySelector('input[type=radio]:checked');
    st.stages[id] = picked ? picked.value : '';
    st.reasons[id] = box.querySelector('[data-reason]').value.trim();
  });
  st.types = [...document.querySelectorAll('#main input[data-type]:checked')].map(x => x.dataset.type);
  st.memo = document.getElementById('memo').value.trim();
  saved[c.run_id] = st;
  persist();
}

document.getElementById('export').onclick = () => {
  const lines = cards.map(c => {
    const st = state(c.run_id);
    if (!['1-조건위반','2-근거','3-단정'].some(k => st.stages[k])) return null;
    const failed = Object.entries(st.stages).filter(([,v]) => v === 'FAIL').map(([k]) => k);
    const reasons = {};
    failed.forEach(k => { if (st.reasons[k]) reasons[k] = st.reasons[k]; });
    return JSON.stringify({
      annotator: 'A', case_id: c.case_id, criteria_memo: st.memo, criteria_version: 'v3.7',
      final: failed.length ? 'FAIL' : 'PASS', reason: '', reasons,
      run_id: c.run_id, stages: st.stages, types: {'2-근거': st.stages['2-근거'] === 'FAIL' ? st.types : []},
      updated_at: new Date().toISOString()
    });
  }).filter(Boolean);
  const blob = new Blob([lines.join('\n') + (lines.length ? '\n' : '')], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'batch100_human_labels_남은25.jsonl';
  a.click();
};
render();
</script>
"""


if __name__ == "__main__":
    main()
