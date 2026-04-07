# Straight Reproduction Manual (SOPBench Runs)

This manual is written for any engineer who wants to reproduce the committed experiment runs with minimal guesswork.

## 1) Prerequisites

- Clone `atlas-flow` and `practical-autoresearch`.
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

Each run has all materials needed for reproducibility:

- `R0/REPRODUCE.md` - pinned commit and exact command
- `scripts/run.sh` - executable command form
- `R0/code/` - config/patch artifacts
- `R0/results/` - expected outputs
- `full-logs.zip` - compressed full logs for audit/debug

## 3) Reproduce Exactly

From `atlas-flow`:

1. Open the run folder and copy the base commit from `R0/REPRODUCE.md`.
2. Checkout that exact commit in `atlas-flow`.
3. Re-export required env vars (`OPENAI_API_KEY`, optional fallback key).
4. Run the command in `R0/REPRODUCE.md` or execute `scripts/run.sh`.
5. Compare your generated `R0/results/` outputs against committed `R0/results/` files.

## 4) Validate Success

Minimum checks:

- `R0/results/round_result.json` exists and score is in expected variance range.
- `R0/results/telescope_summary.json` phase scores are close to the committed run.
- If there is drift, inspect `full-logs.zip` and compare with your current logs.

## 5) Important Notes

- LLM runs are stochastic; small score differences are expected.
- Commit IDs in each `R0/REPRODUCE.md` are the source of truth for code state.
- Do not put secrets in committed files. Use environment variables only.
