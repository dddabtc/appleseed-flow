# R7v6 — Harness Fixes

- Best score: 123/134 = 91.8% (Round 1)
- Based on: R7v5 + harness layer fixes
- Key changes:
  - Stronger commit-to-finish correction (list remaining actions + minimal DAG path)
  - DAG prereq errors list specific required actions
  - Auth/admin prereq errors explicitly mention authenticate_admin_password
- Failures (R1): 11 (missing_action 5, constraint_violation 2, dag_violation 2, action_call_error 2)
- Fixed from R7v5: get_loan_v8/v10, pay_loan_v0, set_safety_box_v0, transfer_funds_v9
- New failure: cancel_credit_card_v3
- Commits: 3734d2c (v6 harness fixes), c5e0a6b (v7 harness hardening)
