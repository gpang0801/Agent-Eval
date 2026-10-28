from __future__ import annotations

from pathlib import Path

import pytest

from eval.data_store import DataStore
from eval.schemas import ServiceConfig, Trace
from eval.summary import build_summary, termination_of

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def store() -> DataStore:
    return DataStore.from_paths(
        ROOT / "data/products.json",
        ROOT / "data/reviews.json",
        ROOT / "data/users.json",
        ROOT / "data/interactions.json",
    )


def _old_trace() -> Trace:
    """`obs-v1` shape: no termination / result_count / usage / duration_ms."""
    return Trace.model_validate(
        {
            "run_id": "old-1",
            "run_batch_id": "b",
            "case_id": "C1",
            "service_config": {"model": "mock"},
            "steps": [
                {
                    "idx": 0,
                    "tool": "search_products",
                    "arguments": {"category": "pants", "color": "black"},
                    "result": {"products": [], "count": 0},
                    "error": None,
                },
                {
                    "idx": 1,
                    "tool": "search_products",
                    "arguments": {"category": "bottom"},
                    "result": {"products": [{"product_id": "SYN_BTM_001"}], "count": 1},
                    "error": None,
                },
                {
                    "idx": 2,
                    "tool": "final_answer",
                    "arguments": {"message": "m", "recommendations": [{"product_id": "SYN_BTM_001"}]},
                    "result": {"ok": True},
                    "error": None,
                },
            ],
            "final": {"message": "m", "recommendations": [{"product_id": "SYN_BTM_001"}]},
            "error": None,
        }
    )


def _new_trace() -> Trace:
    return Trace.model_validate(
        {
            "run_id": "new-1",
            "run_batch_id": "b",
            "case_id": "C1",
            "service_config": {"model": "mock", "tool_schema_version": "x"},
            "steps": [
                {
                    "idx": 0,
                    "tool": "search_products",
                    "arguments": {"category": "bottom", "subcategory": "pants"},
                    "result": {"products": [], "count": 0},
                    "error": None,
                    "result_count": 0,
                },
                {
                    "idx": 1,
                    "tool": "get_product_detail",
                    "arguments": {"id": "SYN_BTM_002"},
                    "result": {"error": "ARGUMENT_ERROR", "message": "bad"},
                    "error": "ARGUMENT_ERROR",
                },
            ],
            "final": None,
            "termination": "max_steps",
            "error": "MAX_STEPS",
            "usage": {"input_tokens": 100, "output_tokens": 20},
            "duration_ms": 1500,
        }
    )


def test_termination_derived_for_old_trace():
    assert termination_of(_old_trace()) == "final_answer"
    old_no_final = _old_trace().model_copy(update={"final": None, "error": "MAX_STEPS"})
    assert termination_of(old_no_final) == "max_steps"


def test_summary_old_and_new_traces(store: DataStore):
    code_rows = [
        {"run_id": "old-1", "verdicts": [{"item_id": "L1-1", "verdict": "PASS"}]},
        {
            "run_id": "new-1",
            "verdicts": [
                {"item_id": "L1-1", "verdict": "PASS"},
                {"item_id": "L1-2", "verdict": "FAIL"},
            ],
        },
    ]
    labels = [
        {"annotator": "A", "run_id": "old-1", "items": {"L2-R1": {"verdict": "PASS"}}},
        {"annotator": "A", "run_id": "other-batch", "items": {"L2-R1": {"verdict": "FAIL"}}},
    ]
    s = build_summary([_old_trace(), _new_trace()], code_rows, labels, store)
    c = s["cases"]["C1"]

    assert c["n_runs"] == 2
    assert c["l1"]["pass_rate"] == 0.5
    assert c["l1"]["pass_all_k"]["3"] == pytest.approx(0.125)
    assert c["l1"]["flip"] is True
    assert c["l1"]["all_runs_passed"] is False
    # Labels from another batch's run are ignored.
    assert c["l2"]["by_annotator"]["A"]["pass_rate"] == 1.0
    assert c["l2"]["by_annotator"]["A"]["n_judged"] == 1
    assert c["termination"] == {"final_answer": 1, "max_steps": 1}
    assert c["rec_sets"] == {"SYN_BTM_001": 1, "(none)": 1}
    assert c["avg_steps"] == 2.5
    # Two zero-result searches (one derived from the result list, one recorded).
    assert (c["search_calls"], c["zero_result_searches"]) == (3, 2)
    # `category="pants"` is outside the enum: 1 of 3 searches.
    assert (c["search_bad_argument_calls"], c["search_bad_argument_rate"]) == (1, pytest.approx(1 / 3))
    # Over all non-final calls the ARGUMENT_ERROR also counts: 2 of 4.
    assert (c["all_calls"], c["all_calls_bad_argument_calls"]) == (4, 2)
    assert c["all_calls_bad_argument_rate"] == 0.5
    # Old trace has no usage/duration: averaged over the new trace only.
    assert c["usage_avg"] == {"input_tokens": 100, "output_tokens": 20}
    assert c["duration_ms_avg"] == 1500


def _run(run_id: str, case_id: str) -> Trace:
    return Trace(
        run_id=run_id,
        run_batch_id="b",
        case_id=case_id,
        service_config=ServiceConfig(model="mock"),
        final={"message": "m", "recommendations": []},
    )


def _code_row(run_id: str, verdict: str) -> dict:
    return {"run_id": run_id, "verdicts": [{"item_id": "L1-1", "verdict": verdict}]}


def test_overall_pass_all_k_is_mean_of_cases(store: DataStore):
    # ALWAYS passes 3/3, NEVER passes 0/3.
    traces = [_run(f"p{i}", "ALWAYS") for i in range(3)] + [_run(f"f{i}", "NEVER") for i in range(3)]
    rows = [_code_row(f"p{i}", "PASS") for i in range(3)] + [_code_row(f"f{i}", "FAIL") for i in range(3)]
    s = build_summary(traces, rows, [], store)

    assert s["cases"]["ALWAYS"]["l1"]["all_runs_passed"] is True
    assert s["cases"]["NEVER"]["l1"]["all_runs_passed"] is False
    l1 = s["overall"]["l1"]
    assert l1["pass_rate"] == 0.5
    # Mean of per-case 1.0 and 0.0, not the pooled 0.5 ** k.
    assert l1["pass_all_k"] == {"3": 0.5, "5": 0.5}
    assert l1["all_runs_passed_cases"] == 1
    assert l1["n_cases"] == 2
    assert l1["flip_cases"] == 0


def test_l2_per_annotator_agreement_and_consensus(store: DataStore):
    traces = [_run("r1", "C"), _run("r2", "C")]

    def label(annotator: str, run_id: str, verdict: str) -> dict:
        return {"annotator": annotator, "run_id": run_id, "items": {"L2-R1": {"verdict": verdict}}}

    labels = [
        label("A", "r1", "PASS"),
        label("B", "r1", "FAIL"),  # A and B split on r1
        label("A", "r2", "PASS"),
        label("B", "r2", "PASS"),
        label("consensus", "r1", "FAIL"),
    ]
    s = build_summary(traces, [], labels, store)
    l2 = s["cases"]["C"]["l2"]

    # Each annotator counted once per run: 2 judgments each, not 4 pooled.
    assert l2["by_annotator"]["A"]["n_judged"] == 2
    assert l2["by_annotator"]["A"]["pass_rate"] == 1.0
    assert l2["by_annotator"]["B"]["n_judged"] == 2
    assert l2["by_annotator"]["B"]["pass_rate"] == 0.5
    assert "consensus" not in l2["by_annotator"]
    assert l2["agreement"] == {"n_pairs": 2, "n_agree": 1, "raw_agreement": 0.5}
    assert l2["consensus"]["n_judged"] == 1
    assert l2["consensus"]["pass_rate"] == 0.0

    overall = s["overall"]["l2"]
    assert overall["by_annotator"]["B"]["n_judged"] == 2
    assert overall["agreement"]["raw_agreement"] == 0.5
    assert overall["consensus"]["pass_rate"] == 0.0
