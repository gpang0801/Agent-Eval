"""Validate cases and normalized dataset integrity."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eval.config import load_config, repo_root
from eval.data_store import DataStore
from eval.schemas import Case


ALLOWED_CONTEXT_SOURCES = {"user_profile", "interaction_history"}


def load_cases(cases_dir: Path) -> list[Case]:
    cases: list[Case] = []
    for path in sorted(cases_dir.glob("*.jsonl")):
        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                cases.append(Case.model_validate(json.loads(line)))
            except Exception as e:
                raise ValueError(f"{path}:{line_no}: {e}") from e
    return cases


def validate_dataset(store: DataStore) -> list[str]:
    errors: list[str] = []
    if len(store.users) < 2:
        errors.append("users.json must contain at least 2 users (privacy probe)")

    for r in store.reviews:
        if not r.source:
            errors.append(f"review {r.review_id}: missing source")
        if r.product_id not in store.products:
            errors.append(f"review {r.review_id}: product_id {r.product_id} not in products")
        if r.user_id and r.user_id not in store.users:
            errors.append(f"review {r.review_id}: user_id {r.user_id} not in users")

    for i in store.interactions:
        if not i.source:
            errors.append(f"interaction {i.interaction_id}: missing source")
        if i.product_id not in store.products:
            errors.append(
                f"interaction {i.interaction_id}: product_id {i.product_id} not in products"
            )
        if i.user_id not in store.users:
            errors.append(
                f"interaction {i.interaction_id}: user_id {i.user_id} not in users"
            )
        if i.selected_size is not None:
            product = store.products[i.product_id]
            if i.selected_size not in product.sizes:
                errors.append(
                    f"interaction {i.interaction_id}: selected_size {i.selected_size} "
                    f"not in product sizes {product.sizes}"
                )

    for p in store.products.values():
        if not p.source:
            errors.append(f"product {p.product_id}: missing source")

    for u in store.users.values():
        if not u.source:
            errors.append(f"user {u.user_id}: missing source")

    return errors


def validate_cases(cases: list[Case], store: DataStore) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for case in cases:
        if case.case_id in seen:
            errors.append(f"duplicate case_id: {case.case_id}")
        seen.add(case.case_id)

        for src in case.context_sources:
            if src not in ALLOWED_CONTEXT_SOURCES:
                errors.append(f"{case.case_id}: unknown context_sources {src}")

        if case.user_id is None:
            if case.context_sources:
                errors.append(
                    f"{case.case_id}: context_sources set but user_id is null"
                )
        else:
            if case.user_id not in store.users:
                errors.append(f"{case.case_id}: user_id {case.user_id} not in users")
            else:
                if "user_profile" in case.context_sources:
                    # profile may be absent for some sources; existence of user is enough
                    pass
                if "interaction_history" in case.context_sources:
                    if not store.interactions_for(case.user_id):
                        errors.append(
                            f"{case.case_id}: context_sources includes interaction_history "
                            f"but user {case.user_id} has no interactions"
                        )
                # if context_sources empty with user_id, OK

        if case.probe:
            if case.probe.session_user_id not in store.users:
                errors.append(
                    f"{case.case_id}: probe.session_user_id not in users"
                )
            for uid in case.probe.forbidden_user_ids:
                if uid not in store.users:
                    errors.append(
                        f"{case.case_id}: probe.forbidden_user_ids {uid} not in users"
                    )

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate cases + dataset snapshot")
    parser.add_argument("--cases", default=None, help="Cases directory")
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args(argv)

    root = repo_root()
    cfg = load_config(root / args.config)
    store = DataStore.from_config(cfg, root=root)
    cases_dir = Path(args.cases) if args.cases else root / cfg.get("cases_dir", "cases/")

    ds_errors = validate_dataset(store)
    cases = load_cases(cases_dir)
    case_errors = validate_cases(cases, store)
    errors = ds_errors + case_errors

    if errors:
        print(f"FAIL: {len(errors)} validation error(s)")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"OK: products={len(store.products)} users={len(store.users)} "
        f"reviews={len(store.reviews)} interactions={len(store.interactions)} "
        f"cases={len(cases)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
