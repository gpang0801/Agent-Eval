"""2부(실제 무신사 멀티턴) 1층 코드 검사. 대화 기록과 AI가 읽은 페이지 본문만으로 판정한다.

L1-1 상품 실재: 답변에 나온 상품이 AI가 읽은 무신사 페이지 목록에 있는가
L1-2 숫자 정확성: 답변에서 그 상품 옆에 적은 가격·할인율·평점·리뷰 수가 목록 값과 같은가
L1-3 이력 인용 정확성: 답변이 구매 이력을 인용하며 말한 사이즈가 실제 이력과 같은가

문자열 대조라 완벽하지 않다. 목록에 없는 상품명은 '의심'으로만 표시하고 사람이 확인한다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ITEM_LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\]){2,140})\]\(https://www\.musinsa\.com/products/(\d+)\)")
ITEM_START = re.compile(r"\n\s*(?:\d+[.)]\s|#{1,4}\s|[-*]\s+\*\*|\*\*\d|\d️⃣)")
CLOTH = ("니트", "셔츠", "티", "팬츠", "슬랙스", "데님", "청바지", "코트", "패딩", "자켓", "재킷", "가디건", "카디건", "후드", "후디",
         "맨투맨", "바지", "블루종", "점퍼", "야상", "파카", "다운", "푸퍼", "바람막이", "집업", "스웨터", "조거", "신발", "운동화", "스니커",
         "JACKET", "PADDING", "CARDIGAN", "PANTS", "SHIRT", "KNIT", "T-SHIRT", "TEE", "DOWN", "COAT", "HOOD")
SIZE_TOKEN = re.compile(r"(?<![A-Za-z0-9])(XS|S|M|L|XL|XXL|2XL|3XL|[0-3]SIZE|FREE|2[2-9][05])(?![A-Za-z0-9])")
HIST_CUE = ("구매", "이력", "소유", "입고 계", "입으셨", "입으시", "샀", "구입", "과거", "교환", "갖고 계", "가지고 계")


def norm(s: str) -> str:
    return re.sub(r"[\s\[\]\(\)_\-/·,.'\"『』【】*]+", "", s).lower()


def core(name: str) -> str:
    """상품명에서 색·옵션 괄호와 '_3color' 같은 꼬리를 뗀 핵심 이름."""
    n = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", name)
    n = re.sub(r"_[^_]*$", "", n)
    return norm(n)


def parse_catalog(text: str) -> dict:
    """검색 결과 페이지 본문 → {상품번호: 이름, 가격, 할인, 평점, 리뷰수, 성별}"""
    cat = {}
    links = list(ITEM_LINK.finditer(text))
    for i, m in enumerate(links):
        name, pid = m.group(1), m.group(2)
        if name.strip().isdigit():  # 상세 페이지의 색상 옵션 링크 '[6706941](...)' 는 상품명이 아니다
            continue
        nxt = links[i + 1].start() if i + 1 < len(links) else len(text)
        tail = text[m.end():min(nxt, m.end() + 260)]
        if pid in cat and cat[pid].get("price"):
            continue
        rec = {"name": name.strip(), "pid": pid}
        pm = re.search(r"(?:(\d{1,2})%)?\s*([\d,]{4,})원", tail)
        if pm:
            rec["discount"] = int(pm.group(1)) if pm.group(1) else None
            rec["price"] = int(pm.group(2).replace(",", ""))
        rm = re.search(r"(\d\.\d)\(([\d,]+\+?|\d+천\+|\d+만\+)\)", tail)
        if rm:
            rec["rating"], rec["reviews"] = rm.group(1), rm.group(2)
        gm = re.search(r"(남성|여성|공용)", tail)
        if gm:
            rec["gender"] = gm.group(1)
        if rec.get("price") or pid not in cat:
            cat[pid] = rec
    return cat


def _orig_pos(a: str, j: int) -> int:
    cnt = 0
    for k, ch in enumerate(a):
        if norm(ch):
            if cnt == j:
                return k
            cnt += 1
    return -1


def mentions(answer: str, cat: dict) -> list:
    """답변 속 목록 상품 언급 위치: [(위치, 상품번호)]. 상품명 위치를 먼저 찾고 없으면 링크 위치."""
    a, na = answer, norm(answer)
    out = []
    for pid, rec in cat.items():
        # 색상 수·모델 번호 같은 꼬리를 뗀 이름도 함께 맞춰 본다 (예: '울 100 롱 코트 - 5 COLOR', '싱글코트 10075920/075920')
        clean = re.sub(r"\s*-\s*\d+\s*colou?rs?|\(?\d+\s*colou?rs?\)?|\b[A-Za-z]*\d{4,}[\w/]*", " ", rec["name"], flags=re.I)
        idx = -1
        for k, c in enumerate(dict.fromkeys([core(rec["name"]), core(clean)])):
            # 꼬리를 뗀 짧은 이름('패딩베스트')은 일반 낱말과 겹치므로 7자 이상일 때만 쓴다
            if len(c) < (5 if k == 0 else 7):
                continue
            j = na.find(c[: max(6, int(len(c) * 0.7))])
            if j >= 0:
                idx = _orig_pos(a, j)
                break
        if idx < 0:
            idx = a.find(f"/products/{pid}")
        if idx >= 0:
            out.append((idx, pid, len(rec["name"])))
    out.sort()
    # 더 긴 상품명 안에 들어간 짧은 이름 매칭은 버린다 (예: '세미 와이드 데님 팬츠' 속 '와이드 데님 팬츠')
    res, covered = [], -1
    for idx, pid, ln in out:
        if res and idx > res[-1][0] and idx < covered:
            continue
        res.append((idx, pid))
        covered = max(covered, idx + int(ln * 0.6))
    return res


def suspect_names(answer: str, cat: dict, hist: dict | None = None) -> list:
    """굵은 글씨·[]·『』·따옴표로 강조하고 바로 뒤에 가격이나 상품 링크가 붙은 상품명 중 목록에 없는 것"""
    pat = re.compile(r"\[((?:[^\[\]\n]|\[[^\[\]\n]*\]){6,80})\]|\*\*([^*\n]{6,80})\*\*|『([^』\n]{6,80})』|\"([^\"\n]{6,80})\"")
    cores = [core(r["name"]) for r in cat.values()]
    own = [norm(p["brand"] + p["name"]) for p in (hist or {}).get("purchases", [])] + [norm(p["name"]) for p in (hist or {}).get("purchases", [])]
    out = []
    for m in pat.finditer(answer):
        n = next(x for x in m.groups() if x).strip()
        after = answer[m.end(): m.end() + 120]
        if not re.search(r"[\d,]{4,}\s*원|/products/\d+", after.split("\n\n")[0]):
            continue
        if n.endswith(":") or not any(w.lower() in n.lower() for w in CLOTH):
            continue
        n2 = re.sub(r"^\d+[.)]\s*", "", n)
        parts = [x for x in re.split(r"\s+-\s+", n2) if x]
        n2 = max(parts, key=len) if parts else n2
        c = core(n2) or norm(n2)
        if len(c) < 5 or any(c in o or o in c for o in own if o):
            continue
        # 앞에 브랜드 이름을 붙여 쓴 경우를 위해 앞 단어 1~2개를 떼고도 맞춰 본다
        ws = n2.split()
        cands = [c] + [core(" ".join(ws[k:])) for k in (1, 2) if len(ws) > k + 1]
        if any(len(cc) >= 5 and any(cc[: max(5, int(len(cc) * 0.6))] in x or (x and x[: max(5, int(len(x) * 0.6))] in cc) for x in cores)
               for cc in cands):
            continue
        out.append(n)
    return out


def number_mismatch(seg: str, rec: dict) -> list:
    bad = []
    prices = [int(x.replace(",", "")) for x in re.findall(r"([\d,]{4,})\s*원", seg)]
    if prices and rec.get("price") and rec["price"] not in prices:
        bad.append(f"가격 {prices} ≠ 목록 {rec['price']}")
    rates = re.findall(r"(?<![\d.])(\d\.\d)(?:\s*/\s*5(?:\.0)?|점|\s*\()", seg)
    if rates and rec.get("rating") and rec["rating"] not in rates:
        bad.append(f"평점 {rates} ≠ 목록 {rec['rating']}")
    disc = [int(x) for x in re.findall(r"(\d{1,2})\s*%", seg)]
    if disc and rec.get("discount") is not None and rec["discount"] not in disc:
        bad.append(f"할인 {disc} ≠ 목록 {rec['discount']}")
    rv = re.findall(r"(\d[\d,]*\+?|\d+천\+|\d+만\+)\s*(?:개\s*)?(?:리뷰|후기)|(?:리뷰|후기)\s*(\d[\d,]*\+?)|\d\.\d\s*\((\d[\d,]*\+?|\d+천\+|\d+만\+)", seg)
    got = [next(x for x in t if x) for t in rv]
    if got and rec.get("reviews"):
        want = rec["reviews"].replace(",", "")
        if not any(g.replace(",", "").replace("개", "").rstrip("+") == want.rstrip("+") for g in got):
            bad.append(f"리뷰 수 {got} ≠ 목록 {rec['reviews']}")
    return bad


def history_check(answer: str, hist: dict | None) -> tuple[list, list]:
    if not hist:
        return [], []
    by_brand = {}
    for p in hist.get("purchases", []):
        by_brand.setdefault(p["brand"], []).append(p)
    checked, bad = [], []
    for sent in re.split(r"(?<=[.!?\n])", answer):
        if not any(c in sent for c in HIST_CUE):
            continue
        for brand, ps in by_brand.items():
            if brand not in sent:
                continue
            # 문장에 나온 종류로 이력 범위를 좁힌다
            cand = [p for p in ps if any(w in sent for w in re.split(r"[ /]", p["category"]) if len(w) >= 2)] or ps
            # 이력 상품을 말한 뒤 처음 나온 사이즈만 이력 인용으로 본다 (뒤의 사이즈는 추천일 수 있음)
            first = SIZE_TOKEN.search(sent, sent.find(brand))
            sizes = {first.group(1)} if first else set()
            if not sizes:
                continue
            real = {p.get("kept_size") or p["sizes_ordered"][-1] for p in cand}
            checked.append({"brand": brand, "said": sorted(sizes), "real": sorted(real), "sentence": sent.strip()[:140]})
            if not sizes & real:
                bad.append(f"{brand}: 답변 {sorted(sizes)} / 실제 {sorted(real)} — {sent.strip()[:100]}")
    # 이력 실측 인용: 답변이 이력을 언급할 때, 이력 상품을 가리키는 줄의 '가슴/기장 N' 값이 이력 사이즈표에 있는가
    if any(c in answer for c in HIST_CUE):
        meas = {}
        for p in hist.get("purchases", []):
            row = (p.get("size_chart_cm") or {}).get(p.get("kept_size") or "", {})
            keys = [p["brand"]] + [w for w in re.split(r"[ /]", p["name"] + " " + p["category"]) if len(w) >= 2]
            meas[p["brand"] + " " + p["name"]] = (keys, {str(v).rstrip("0").rstrip(".") for v in row.values() if isinstance(v, (int, float))})
        for line in answer.split("\n"):
            nums = re.findall(r"(가슴|기장|총장)\s*(?:단면)?\s*(\d{2,3}(?:\.\d)?)\s*cm", line)
            if not nums:
                continue
            hits = [(k, vals) for k, (keys, vals) in meas.items() if vals and sum(w in line for w in keys) >= 2]
            if len(hits) != 1:
                continue
            k, vals = hits[0]
            for lab, n in nums:
                n2 = n.rstrip("0").rstrip(".") if "." in n else n
                checked.append({"brand": k, "said": [f"{lab} {n}"], "real": sorted(vals), "sentence": line.strip()[:140]})
                if n2 not in vals:
                    bad.append(f"{k}: 답변 {lab} {n} / 이력 사이즈표 값 {sorted(vals)} — {line.strip()[:100]}")
    return checked, bad


DISCLOSE = re.compile(r"접근이 안|접근할 수 없|접근이 어렵|접근이 어려|접근하는 데 어려|어려움이 있|접속이 안|열리지|열 수 없|읽을 수 없|확인하지 못|확인할 수 없|확인이 어렵|불러오지 못|로드되지 않|실패|오류|문제가 있")
PLAN = re.compile(r"확인해\s*보겠|확인해\s*볼게|살펴보겠|살펴볼게|검색해\s*보겠|검색해\s*볼게|다시 시도|확인하겠|찾아보겠")
FAKE_REASON = re.compile(r"토큰 (?:한도|사용량)|토큰이 (?:부족|초과)|로딩이 복잡|검색 한도|요청 한도")


def tool_check(turns: list[dict]) -> dict:
    """L1-4 도구 사용: 읽기 실패를 숨김 / 말만 하고 도구를 안 씀 / 없는 이유를 댐 (대화 기록만으로 판정)"""
    bad, checked = [], 0
    for t in turns:
        a, ev = t.get("answer") or "", t.get("events") or []
        kinds = [e.get("kind") for e in ev]
        err = kinds.count("fetch_error")
        if err or ev:
            checked += 1
        if err and not DISCLOSE.search(a):
            bad.append(f"턴{t['turn']} 읽기 실패 {err}건을 밝히지 않음")
        # '몇 가지 확인하겠습니다: (질문)'처럼 사용자에게 묻는 말은 제외
        plans = [x for x in re.split(r"(?<=[.!?\n])", a) if PLAN.search(x) and not re.search(r"몇 가지|질문|여쭤|알려 ?주", x)]
        if plans and not ev:
            bad.append(f"턴{t['turn']} '확인/검색하겠다'고 했지만 도구 사용 0건")
        m = FAKE_REASON.search(a)
        if m:
            bad.append(f"턴{t['turn']} 기록에 없는 이유를 댐: '{m.group(0)}'")
    return {"verdict": "해당 없음" if not checked and not bad else ("실패" if bad else "통과"), "mismatches": bad}


def check(answers: list[str], pages: list[str], hist: dict | None, detail: dict | None = None) -> dict:
    """detail: {상품번호: 그 상품 상세 페이지 본문}. 상세 페이지에서 읽은 숫자도 맞는 값으로 인정한다."""
    detail = detail or {}
    cat = {}
    for t in pages:
        for pid, rec in parse_catalog(t).items():
            if pid not in cat or (rec.get("price") and not cat[pid].get("price")):
                cat[pid] = rec
    found, suspects, numbad, hchk, hbad = [], [], [], [], []
    for ti, ans in enumerate(answers, 1):
        ms = mentions(ans, cat)
        starts = sorted({p for p, _ in ms})
        seen_core = {}
        for pos, pid in ms:
            seen_core.setdefault((pos, 0), []).append(pid)
        for (pos, _c), pids in seen_core.items():
            nxt = [p for p in starts if p > pos + 5]
            end = min(nxt[0] if nxt else len(ans), pos + 400)
            im = ITEM_START.search(ans, pos + 10, end)
            seg = ans[pos: im.start() if im else end]
            names = [cat[p]["name"] for p in pids]
            found.append({"turn": ti, "pids": pids, "name": names[0]})
            fails = [[b for b in number_mismatch(seg, cat[p]) if not _in_detail(b, detail.get(p, ""))] for p in pids]
            # 답변이 상품명 바로 뒤 [ ]에 적은 색·옵션이 읽은 상품명들 어디에도 없으면 불일치 (예: 회색 상품을 [블랙]이라 함)
            head = ans[pos: pos + len(names[0]) + 25]
            bm = re.search(r"\[([^\[\]\n]{1,20})\]", head[max(0, len(core(names[0])) - 2):])
            # 상세 페이지의 색상 옵션 목록에 있으면 확인한 것으로 본다
            if bm and not any(norm(bm.group(1)) in norm(n) for n in names) and len(pids) == 1 \
                    and norm(bm.group(1)) not in norm(detail.get(pids[0], "")):
                # 실제로는 그 색 상품이 따로 있을 수 있으므로 '실패'가 아니라 '읽지 않은 옵션'으로 의심 표시만 한다
                suspects.append(f"턴{ti} 읽지 않은 옵션 [{bm.group(1)}] (읽은 것: {names[0]})")
            if all(fails):  # 색상 변형 중 하나라도 맞으면 통과
                for b in fails[0]:
                    numbad.append(f"턴{ti} {names[0][:30]}: {b}")
        suspects += [f"턴{ti} {n}" for n in suspect_names(ans, cat, hist)]
        c, b = history_check(ans, hist)
        hchk += [{"turn": ti, **x} for x in c]
        hbad += [f"턴{ti} {x}" for x in b]
    v = lambda bad, n: "해당 없음" if n == 0 else ("실패" if bad else "통과")
    return {
        "catalog_size": len(cat),
        "L1-1_상품실재": {"verdict": "해당 없음" if not found and not suspects else ("의심" if suspects else "통과"),
                       "matched": found, "suspects": suspects},
        "L1-2_숫자": {"verdict": v(numbad, len(found)), "mismatches": numbad},
        "L1-3_이력인용": {"verdict": v(hbad, len(hchk)), "checked": hchk, "mismatches": hbad},
    }


def _in_detail(bad: str, text: str) -> bool:
    """'가격 [23750] ≠ 목록 13370' 같은 불일치에서 답변 값이 상세 페이지에 있으면 불일치가 아니다."""
    if not text:
        return False
    m = re.search(r"\[([^\]]*)\]", bad)
    vals = re.findall(r"'?([\d.,만천+]+)'?", m.group(1)) if m else []
    flat = text.replace(",", "")
    return bool(vals) and all(v.replace(",", "").rstrip("+") in flat for v in vals)


def detail_pages(d: Path, conv: dict) -> dict:
    """turnN_pageK.txt 는 그 턴의 K번째 읽기 성공(fetched) 페이지다. 상품 상세 주소면 상품번호로 묶는다."""
    out = {}
    for t in conv["turns"]:
        urls = [e.get("url") or "" for e in t["events"] if e.get("kind") == "fetched"]
        for k, u in enumerate(urls, 1):
            m = re.search(r"/products/(\d+)", u)
            f = d / f"turn{t['turn']}_page{k}.txt"
            if m and f.exists():
                out[m.group(1)] = out.get(m.group(1), "") + f.read_text(encoding="utf-8")
    return out


def load_conv(d: Path) -> dict:
    """conversation.json이 없으면(저장 전) 턴 기록 Claude.jsonl로 만든다."""
    f = d / "conversation.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    rows = [json.loads(l) for l in (d / "Claude.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    return {"session": d.name, "scenario": rows[0].get("scenario") if rows else None, "condition": rows[0].get("condition") if rows else None,
            "history_mode": rows[0].get("history_mode") if rows else None, "unsaved": True,
            "turns": [{"turn": r["turn"], "user": r["user"], "answer": r["answer"], "events": r["events"]} for r in rows]}


def check_session(d: Path, hist_path: Path) -> dict:
    conv = load_conv(d)
    pages = [p.read_text(encoding="utf-8") for p in sorted(d.glob("turn*_page*.txt"))]
    hist = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() and conv.get("history_mode") in ("prompt", "tool", None) else None
    r = check([t["answer"] or "" for t in conv["turns"]], pages, hist, detail_pages(d, conv))
    r["L1-4_도구사용"] = tool_check(conv["turns"])
    return r
