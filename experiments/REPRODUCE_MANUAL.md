# Straight Reproduction Manual (SOPBench Runs)

This manual is written for any engineer who wants to reproduce the committed experiment runs with minimal guesswork.

## 1) Prerequisites

- Clone `appleseed-flow` and `practical-autoresearch`.
- Use the same Python runtime used by these runs, or an equivalent environment that can run `engine.autoresearch.run_autoresearch`.
- Set API keys as environment variables (never hardcode in scripts):
  - `OPENAI_API_KEY`
  - `OPENAI_API_KEY_FALLBACK` (only for fallback runs)

Example (bash):

```bash
export OPENAI_API_KEY="<your_primary_key>"
export OPENAI_API_KEY_FALLBACK="<your_fallback_key>"
```

## 2) Pick a Run Folder

Each run has all materials needed for reproducibility. The **round root** is the directory that directly contains `code/`, `results/`, and `scripts/` (often named `R0/`, `R10/`, etc., or nested under a timestamped run folder as `.../R0/`).

- `REPRODUCE.md` (at round root) — pinned commit and exact command
- `scripts/run.sh` — executable command form (path may be under round root or run folder)
- `code/` — config/patch artifacts
- `results/` — expected outputs
- `full-logs.zip` (when present at experiment batch root) — compressed full logs for audit/debug

## 3) Reproduce Exactly

From `appleseed-flow`:

1. Open the run folder and copy the base commit from `REPRODUCE.md` at the round root.
2. Checkout that exact commit in `appleseed-flow`.
3. Re-export required env vars (`OPENAI_API_KEY`, optional fallback key).
4. Run the command in `REPRODUCE.md` or execute `scripts/run.sh`.
5. Compare your generated `results/` outputs against committed `results/` files under that round.

## 4) Validate Success

Minimum checks:

- `results/round_result.json` exists and score is in expected variance range.
- `results/telescope_summary.json` phase scores are close to the committed run.
- If there is drift, inspect `full-logs.zip` and compare with your current logs.

## 5) Important Notes

- LLM runs are stochastic; small score differences are expected.
- Commit IDs in each round-root `REPRODUCE.md` are the source of truth for code state.
- Do not put secrets in committed files. Use environment variables only.
