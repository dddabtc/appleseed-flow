# Design — round_0_control_baseline_recheck

Run an unmodified baseline control first to establish variance before testing
targeted prompt changes.

## Source code

- Commit: f8a1840e77693e4e6ce97ef2d3d0b721058276b4
- Short: f8a1840
- Branch: main (preserved as `experiment/rightcodes-fallback-96pct`)
- Message: feat: add openai-compatible endpoint fallback
- Repo: /home/ubuntu/clawd/appleseed-flow
- Run date: 2026-03-30 ~23:30 UTC
- NOTE: git_snapshot.json reconstructed post-hoc; see REPRODUCE.md in this round root for full details

## Run configuration

- Model: gpt-5.4
- API: https://www.right.codes/codex/v1 (no fallback)
- Tasks: data/bank_tasks.json (134 variants)
- Max steps: 18, Max rounds: 1
- Baseline: 0.91, Threshold: 0.02

## Results

- Score: 129/134 = 96.27% (ACCEPT)
- Failures: get_loan_v5, pay_loan_v3, transfer_funds_v0/v1/v6

## Modifications
```json
{
  "agent_loop": {
    "prompt_suffix": "",
    "few_shot": [],
    "max_history_tools": 0
  }
}
```
