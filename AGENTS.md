# appleseed-flow AGENTS.md

This file is the mandatory pre-read for ANY work on appleseed-flow. If you're touching this repo, you MUST follow these rules.

## Hard Rules (violations = broken experiments)

### 1. No hand-written Python loops for autoresearch
- Autoresearch MUST run via YAML flow (`flows/autoresearch-loop.yaml`) through FlowRunner
- NEVER directly instantiate `InnerLoop` and call `run_round()` in a loop
- This is P0: deterministic logic is compiled and executed, not hand-coded

### 2. Always read methodology first
Before writing ANY code or spawning ANY subagent for appleseed-flow:
1. Read `README.md` → Methodology section
2. Read `DESIGN_AUTORESEARCH_SOPBENCH.md` → P0-P7 principles
3. Read `https://github.com/dddabtc/practical-autoresearch/blob/main/docs/methodology.md` → full methodology (telescope, monitoring, failure sampling, acceptance gates, experiment directory, etc.)
4. Follow them ALL

### 3. Subagent task template
When spawning a subagent for appleseed-flow work, the task MUST include:
```
先读以下文件理解方法论和约束：
1. README.md 的 Methodology section
2. DESIGN_AUTORESEARCH_SOPBENCH.md 的 P0-P7 原则
3. practical-autoresearch methodology: https://github.com/dddabtc/practical-autoresearch/blob/main/docs/methodology.md
   （重点：§16 monitoring, §17 experiment directory, §19 failure sampling, §4 post-round analysis）
按这些原则执行任务。
```

### 4. Execution chain (P1)
Every tool call follows: inject → call LLM → audit → execute/reject+retry
- inject: constraints + tools + env + memory into prompt
- audit: check against constraints, DAG prerequisites, schema
- violates → block + feedback + retry (consumes step budget)
- passes → execute tool → log result

### 5. Four hooks required (P2)
`agent_loop.py` must have: `pre_llm`, `post_llm`, `pre_tool`, `post_tool`

### 6. Telescope evaluation (P3)
All evaluations use progressive telescope: smoke(5) → POC(20) → full(134)
- Smoke failure → stop early
- POC below baseline → stop early
- Only full determines final score

### 7. Acceptance gate (P4)
- ACCEPT: score > baseline + threshold
- REJECT: score ≈ baseline (noise)
- 2 consecutive REJECTs → plateau stop
- Gate logic is deterministic, no LLM involved

### 8. Experiment directory structure (P5)
Every experiment round goes in `experiments/<benchmark>/R{n}/`:
```
R{n}/
  scripts/     — run scripts
  code/        — code patches
  logs/        — compressed logs (.log.gz)
  results/     — JSON results
  design.md    — written BEFORE running
  plan.md      — written BEFORE running
  thoughts.md  — analysis AFTER results
  report.md    — final report AFTER results
  current_status.md — live status
```

### 8.5 Monitoring is mandatory for long runs
Per practical-autoresearch methodology §16:
- Long-running experiments (>10 min) MUST report progress automatically
- Report at 25% / 50% / 75% / 100% milestones
- Report every 10 minutes while still running
- Report final summary on completion
- Alert immediately on crash/failure when a notification channel is configured

### 9. CI must pass (P6)
Before pushing:
- `python3 scripts/check_experiment_artifacts.py` — artifact completeness
- `python3 scripts/check_architecture_compliance.py` — P0-P7 compliance
- `python3 scripts/validate_flow.py flows/*.yaml` — flow self-validation
- `pytest tests/ -q -m "not functional"` — unit tests

### 10. No ground truth cheating
- Never read `action_should_succeed` from task data
- Never modify SOPBench evaluator
- Constraint gate must be pure deterministic logic

## Current State

- Best score: v6 R1 = 123/134 = 91.8% (YAML flow + harness fixes)
- Original R7v2 = 122/134 = 91.0% (benchmark mode, early-done gate)
- R7v3 = 121/134 = 90.3% (production mode, inject + audit + retry)
- Target: 95% (127/134) — need to fix 4 more tasks
- Bottleneck: missing_action (5), constraint_violation (2), dag_violation (2), action_call_error (2)
- LLM: gpt-5.4
- API: https://www.right.codes/codex/v1

## Key Files

- `flows/autoresearch-loop.yaml` — main autoresearch YAML flow
- `flows/autoresearch-telescope.yaml` — telescope sub-flow
- `engine/autoresearch/run_autoresearch.py` — CLI entry (loads YAML flow)
- `engine/autoresearch/flow_tools.py` — step handlers for YAML flow
- `engine/steps/agent_loop.py` — core agent loop with hooks
- `engine/sopbench/compiler.py` — task compiler
- `engine/sopbench/dag_engine.py` — DAG engine
- `engine/tools/bank/domain_tools.py` — bank domain tools
- `DESIGN_AUTORESEARCH_SOPBENCH.md` — design document with P0-P7
- `data/bank_tasks.json` — 134 bank benchmark tasks

### 11. Subagent timeout
- 不要手动设 `runTimeoutSeconds`，用系统默认值
- 之前因为设太短导致多次超时，浪费时间和 token

### 12. Autoresearch 启动后必须设置 monitoring
每次启动 autoresearch 后，必须同时：
1. 设置 cron job 每 10 分钟检查 log 并发 Telegram 进度通知
2. cron payload 里必须包含 `message tool (channel=telegram, to=660451611)` 指令
3. 在 25%/50%/75%/100% milestone 和 round 完成时发通知
4. 进程结束后发最终结果并 disable cron
5. 不要等用户来问进度——这是 §16 的硬要求
6. 每轮 round 的 report 必须包含（详细，不能省略）：
   - hypothesis 名称
   - hypothesis 完整描述（为什么选这个、解决什么问题）
   - modifications 详情（完整 prompt_suffix 文本、few_shot 内容、max_steps、max_history_tools 等所有参数）
   - smoke/POC/full 的 score
   - verdict（ACCEPT/REJECT）和原因
   - 失败 task 列表和分类
   - 与 baseline 的对比
   - 下一步建议

### 13. 每轮 round 结束后必须做失败分析再进入下一轮
autoresearch 不能盲目进入下一轮。每轮 round 结束后必须：
1. 列出所有失败 task，分类（missing_action / dag_violation / action_call_error / constraint_violation）
2. 对比上一轮，找出新增回归和修复
3. 分析每个失败是 LLM 随机性还是系统性问题
4. 如果有系统性问题，先在 harness 层做确定性修复
5. 修复后再启动下一轮
6. 不要跳过分析直接跑下一轮——这浪费 token 且不会提升分数

1. **Hand-writing Python autoresearch loop** — violated P0, wasted a session
2. **Spawning subagent without methodology reference** — subagent wrote code that didn't follow principles
3. **Injecting too many constraints into prompt** — made LLM over-cautious, score dropped (R7v3 lesson)
4. **Not compressing logs before commit** — CI fails on raw .log files
5. **Updating report.md before results** — placeholder content overwrites final report
- gpt-5.4 不用于长线操作（目录整理、README 更新等），只用于短任务（进度检查、单文件修改）；长线操作用 claude-opus-4-6
