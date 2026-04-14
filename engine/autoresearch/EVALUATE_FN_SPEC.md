# evaluate_fn Specification

This is the missing glue between autoresearch loop and SOPBench evaluation.

## Signature

```python
def evaluate_fn(
    hypothesis: dict | None = None,
    subset: str = "full",
    llm_url: str = "http://192.168.1.136:11434",
    llm_model: str = "ollama/qwen3.5:9b",
    tasks_path: str = "data/bank_tasks.json",
) -> dict:
    """Run SOPBench evaluation for the current engine state.

    Args:
        hypothesis: {
            "change_description": str,   # What to modify
            "target_component": str,     # Which component to change
            "expected_impact": str       # Predicted improvement
        }
        subset: "smoke" (5 tasks) | "poc" (20 tasks) | "full" (134 tasks)
        llm_url: LLM API base URL
        llm_model: LLM model identifier
        tasks_path: Path to bank_tasks.json

    Returns:
        {
            "pass_rate": float,          # 0.0 to 1.0
            "total_tasks": int,
            "passed": int,
            "failed": int,
            "failures": list[dict],      # Per-task failure details
            "error_breakdown": dict,     # {error_type: count}
            "subset": str,               # Which subset was run
            "timestamp": str             # ISO timestamp
        }
    """
```

## Implementation Requirements

1. Must work with real LLM (Ollama qwen3.5:9b at 192.168.1.136)
2. Must use appleseed-flow compiler (NOT prompt injection)
3. Must run through FlowRunner (NOT direct SOPBench CLI)
4. Must support smoke/poc/full subsets
5. Must collect failure details for the failure classifier
6. Must be resumable (checkpoint support)

## InnerLoop Integration

InnerLoop.run_round() expects evaluate_fn as:

```python
def evaluate_fn(count: int | None, mode: str) -> tuple[float, dict]:
    """Called by InnerLoop.run_round().

    Args:
        count: Number of tasks to run (None = all).
        mode: "smoke", "poc", or "full".

    Returns:
        (score, details) where score is 0.0-1.0 pass rate.
    """
```

## Current Status

IMPLEMENTED — see `engine/autoresearch/evaluate_fn.py`.
