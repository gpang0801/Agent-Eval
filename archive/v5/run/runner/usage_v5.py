"""Token usage and estimated cost of a batch, from saved traces.
Usage: python runner/usage_v5.py <batch_id> [in_price out_price]   (USD per 1M tokens; default Haiku 4.5: 1 / 5)
Cache writes are billed at 1.25x input, cache reads at 0.1x input."""
import glob, json, sys
from pathlib import Path
RUN = Path(__file__).resolve().parents[1]
batch = sys.argv[1]
pin, pout = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (1.0, 5.0)
tot = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
n = errs = 0
for f in glob.glob(str(RUN / "runs" / batch / "*.json")):
    t = json.load(open(f)); n += 1; errs += bool(t.get("error"))
    for k in tot: tot[k] += (t.get("usage") or {}).get(k, 0) or 0
cost = (tot["input_tokens"] * pin + tot["cache_creation_input_tokens"] * pin * 1.25 + tot["cache_read_input_tokens"] * pin * 0.1 + tot["output_tokens"] * pout) / 1e6
print(f"runs {n} (errors {errs}) | tokens {tot} | est. cost ${cost:.2f} (${cost / max(n, 1):.3f}/run)")
