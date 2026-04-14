# Autoresearch Loop — Appleseed Flow Example

An [Appleseed Flow Engine](../../README.md) implementation of the [practical-autoresearch](https://github.com/dddabtc/practical-autoresearch) methodology.

This example encodes the full autoresearch methodology — baseline discipline, telescope evaluation, 5-question analysis, acceptance gates, SOTA scanning, and durable file-based state — as a declarative YAML flow that the Appleseed Flow engine can execute, checkpoint, and resume.

---

## Files

```
examples/practical-autoresearch/
├── README.md                           # This file
├── autoresearch-loop.yaml              # Main flow — full methodology loop
├── autoresearch-telescope.yaml         # Subflow — telescope evaluation method
├── autoresearch-round-template.yaml    # Standalone single-round template
└── tests/
    └── test_autoresearch_flow.py       # Schema & structure tests
```

---

## How it works

The main flow (`autoresearch-loop.yaml`) runs:

```
Setup → Baseline Verification → [Experiment Round × N] → Final Report
```

Each experiment round contains all 10 steps of the methodology:

1. Read current status (CURRENT_STATUS.md, program.md, ledger.jsonl)
2. Select next hypothesis from the queue
3. Human review (auto-approve available)
4. Execute experiment via telescope method (subflow)
5. Deep 5-question analysis
6. Acceptance gate (ACCEPT / REJECT / EXPLORE)
7. Write round log and ledger entry
8. Update CURRENT_STATUS.md
9. SOTA scan (controlled adoption)
10. Check stop conditions (target reached / plateau / budget exhausted)

The **telescope subflow** (`autoresearch-telescope.yaml`) implements §2 of the methodology:

```
Coarse Sweep → [signal?] → Fine-Tune → [viable?] → Scale Run → Summary
```

Each phase can exit early to the summary if no signal is found — scaling amplifies signal, it does not create it.

---

## Methodology → Flow Step Mapping

| Methodology Section | Flow Step(s) | File |
|---|---|---|
| §1 Baseline Must Be Trustworthy | `verify_baseline`, `baseline_gate`, `baseline_unstable_halt` | `autoresearch-loop.yaml` |
| §2 Telescope Method: Coarse → Fine → Scale | `coarse_sweep`, `coarse_analysis`, `fine_tune_gate`, `fine_tune`, `scale_gate`, `scale_run`, `telescope_summary` | `autoresearch-telescope.yaml` |
| §3 Direction Over Results | `select_hypothesis` (prompt references §3) | `autoresearch-loop.yaml` |
| §4 Every Round Must End in Analysis | `deep_analysis` (5-question mandatory) | `autoresearch-loop.yaml` |
| §5 Keep Changes Attributable | `select_hypothesis` (one hypothesis per round) | `autoresearch-loop.yaml` |
| §6 Separate Fast / Strong Validation | `acceptance_gate` (branch with threshold logic) | `autoresearch-loop.yaml` |
| §8 Small Sample Warning | `deep_analysis` (flags n<30 as unreliable) | `autoresearch-loop.yaml` |
| §9 Continuous SOTA Scanning | `sota_scan` (controlled adoption, not blind) | `autoresearch-loop.yaml` |
| §11 Durable Files Beat Session Memory | `setup_workspace`, `read_status`, `write_round_log`, `update_status` | `autoresearch-loop.yaml` |
| §12 Suggested Operating Rhythm | `experiment_loop` (loop structure), `check_stop_condition` (plateau protocol) | `autoresearch-loop.yaml` |
| §14 Single Ledger Principle | `read_ledger`, `write_ledger` (append-only) | `autoresearch-loop.yaml` |
| §16 Mandatory Experiment Logging | `write_round_log` (per-round persistent log) | `autoresearch-loop.yaml` |
| §17 Experiment Directory Structure | `write_round_log` (writes to `experiments/NNN/`) | `autoresearch-loop.yaml` |
| §19 Failure Case Sampling | `deep_analysis` (classifies failures in prompt) | `autoresearch-loop.yaml` |
| §20 Acceptance Gate | `acceptance_gate` → `apply_accept` / `apply_reject` / `apply_explore` | `autoresearch-loop.yaml` |

---

## Usage

### Prerequisites

- A project directory with the [recommended structure](https://github.com/dddabtc/practical-autoresearch#recommended-durable-files):

```
my-research/
├── program.md           # Goals, constraints, hypothesis queue
├── ledger.jsonl         # Append-only experiment history
├── CURRENT_STATUS.md    # Resumable snapshot
├── experiments/         # Per-round logs and artifacts
├── eval/                # Evaluation harness
│   └── run.py           # eval_command target
└── src/                 # System under test
```

- Appleseed Flow engine installed (`pip install appleseed-flow` or from the [repo root](../../))

### Run the full loop

```bash
appleseed-flow run examples/practical-autoresearch/autoresearch-loop.yaml \
  --input research_question="How can we improve retrieval accuracy on temporal queries?" \
  --input project_dir=./my-research \
  --input eval_command="python eval/run.py" \
  --input target_metric_threshold=0.80 \
  --input max_rounds=10
```

### Run a single round

Use the round template for manual round-by-round execution:

```bash
appleseed-flow run examples/practical-autoresearch/autoresearch-round-template.yaml \
  --input project_dir=./my-research \
  --input round_number=1 \
  --input eval_command="python eval/run.py" \
  --input research_question="Improve retrieval accuracy" \
  --input target_metric_threshold=0.80 \
  --input baseline_score=0.65
```

### Run the telescope subflow standalone

```bash
appleseed-flow run examples/practical-autoresearch/autoresearch-telescope.yaml \
  --input project_dir=./my-research \
  --input eval_command="python eval/run.py" \
  --input hypothesis="Use temporal context window for date-range queries" \
  --input baseline_score=0.65
```

---

## Checkpoint & Resume

The flow uses Appleseed Flow's checkpoint strategy (`after_each_step`) to enable resumability — a core principle of the methodology (§11: durable files beat transient session memory).

**How it works:**

1. After every step completes, the engine saves a checkpoint with the full execution state.
2. If the process is interrupted (crash, reboot, timeout), the flow resumes from the last completed step.
3. The flow also maintains its own durable files (`CURRENT_STATUS.md`, `ledger.jsonl`, `experiments/NNN/round-log.md`) so that even without engine checkpoints, a new session can understand what happened.

**Resume a stopped flow:**

```bash
appleseed-flow resume --execution-id <id>
```

**Why both engine checkpoints AND file-based state?**

- Engine checkpoints handle the mechanical resume (which step to run next, variable values).
- File-based state handles the semantic resume (what the research learned, where it left off).
- Together they guarantee that no progress is lost, whether the interruption is technical (process crash) or human (session timeout, handoff to another researcher).

---

## Running Tests

From the repo root:

```bash
python -m pytest examples/practical-autoresearch/tests/ -v
```

Tests validate:
- All YAML files parse correctly
- Schema compliance with the Appleseed Flow engine
- All methodology sections are represented
- Step types, tool references, and prompt templates are valid
- Cross-flow consistency (subflow references match actual files)
- No duplicate step IDs

---

## Links

- **Original methodology**: [practical-autoresearch](https://github.com/dddabtc/practical-autoresearch) — the playbook this flow implements
- **Appleseed Flow Engine**: [repo root](../../README.md) — the engine that executes this flow
- **Engine design docs**: [docs/DESIGN.md](../../docs/DESIGN.md) — architecture and YAML DSL reference
- **Other examples**: [flows/](../../flows/) — simpler flow examples
