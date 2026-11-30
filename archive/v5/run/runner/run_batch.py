"""Run a case batch with the project's own run_assistant, using a urllib-based
Messages API client (the anthropic SDK is not installable here).

Usage: python runner/run_batch.py <run_root> <cases_dir> <batch_id> <n_runs> <git_commit>\nRe-running the same command resumes: finished runs are kept, failed ones move to runs/<batch>_failed/.
Reads ANTHROPIC_API_KEY from the nearest .env (run folder or a parent, e.g. the repo root) without printing it.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

root = Path(sys.argv[1]).resolve()
cases_dir, batch, n_runs, commit = Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
sys.path.insert(0, str(root / "src"))

from eval.assistant import ModelClient, build_service_config, run_assistant, save_trace  # noqa: E402
from eval.config import load_config  # noqa: E402
from eval.data_store import DataStore  # noqa: E402
from eval.validate_cases import load_cases  # noqa: E402

key = None
env = next((d / ".env" for d in [root, *root.parents] if (d / ".env").is_file()), None)
if env is None:
    sys.exit(".env not found in run folder or any parent")
for line in env.read_text(encoding="utf-8").splitlines():
    if line.strip().startswith("ANTHROPIC_API_KEY="):
        key = line.split("=", 1)[1].strip().strip('"').strip("'")
if not key:
    sys.exit("ANTHROPIC_API_KEY missing")


class HttpAnthropicClient(ModelClient):
    """Same request/response mapping as eval.assistant.AnthropicModelClient."""

    def __init__(self, model: str, temperature: float, max_tokens: int) -> None:
        self.model, self.temperature, self.max_tokens = model, temperature, max_tokens

    def next(self, *, system, messages, tools):
        # Prompt caching: identical prompt, only billing changes. Breakpoints: end of tools, end of system, last message block.
        import copy
        sys_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}] if isinstance(system, str) else system
        tools_c = copy.deepcopy(tools)
        if tools_c: tools_c[-1]["cache_control"] = {"type": "ephemeral"}
        msgs = copy.deepcopy(messages)
        if msgs:
            last = msgs[-1]
            if isinstance(last.get("content"), str):
                last["content"] = [{"type": "text", "text": last["content"], "cache_control": {"type": "ephemeral"}}]
            elif isinstance(last.get("content"), list) and last["content"]:
                last["content"][-1]["cache_control"] = {"type": "ephemeral"}
        body = json.dumps({
            "model": self.model, "max_tokens": self.max_tokens, "temperature": self.temperature,
            "system": sys_blocks, "tools": tools_c, "messages": msgs,
        }).encode("utf-8")
        for attempt in range(4):
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages", data=body, method="POST",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    resp = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 3:
                    time.sleep(5 * (attempt + 1)); continue
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from None
        text_parts, tool_calls = [], []
        for block in resp.get("content", []):
            if block.get("type") == "text":
                text_parts.append(block["text"])
            elif block.get("type") == "tool_use":
                tool_calls.append({"id": block["id"], "name": block["name"], "arguments": dict(block.get("input") or {})})
        u = resp.get("usage") or {}
        usage = {k: u[k] for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens") if isinstance(u.get(k), int)}
        return {"text": "\n".join(text_parts) or None, "tool_calls": tool_calls, "usage": usage}


cfg = load_config(root / "config.yaml")
store = DataStore.from_config(cfg, root=root)
svc, prompt = build_service_config(cfg, root, store)
svc = svc.model_copy(update={"git_commit": commit})  # copy of this exact commit; no .git here
client = HttpAnthropicClient(svc.model, svc.temperature, svc.max_tokens)
runs_dir = root / "runs"
# Resume: (case, repeat) pairs that already ended with final_answer are skipped, so re-running the same command fills only the gaps.
done = set()
for f in (runs_dir / batch).glob("*.json"):
    tt = json.loads(f.read_text(encoding="utf-8"))
    if tt.get("termination") == "final_answer" and not tt.get("error"):
        done.add((tt["case_id"], tt.get("repeat_idx")))
    else:
        bad = runs_dir / f"{batch}_failed"; bad.mkdir(parents=True, exist_ok=True); f.rename(bad / f.name)
STOP = ("credit balance", "HTTP 401", "HTTP 403", "invalid x-api-key", "URLError", "timed out")  # stop instead of saving dozens of empty failures
for case in load_cases(cases_dir):
    for i in range(1, n_runs + 1):
        if (case.case_id, i) in done:
            continue
        t = run_assistant(case, store, svc, client, prompt, batch, repeat_idx=i)
        if t.error and any(s in t.error for s in STOP):
            sys.exit(f"STOPPED at {case.case_id} #{i}: billing/auth error ({t.error[:120]}). Nothing saved for this run; fix and re-run the same command.")
        save_trace(t, runs_dir)
        recs = [r.product_id for r in (t.final.recommendations if t.final else [])]
        print(f"{case.case_id} #{i} {t.termination} steps={len(t.steps)} recs={recs} err={(t.error or '')[:80]}", flush=True)
