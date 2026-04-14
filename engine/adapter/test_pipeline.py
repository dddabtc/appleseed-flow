"""Integration test: 5-task pipeline (compiler → adapter → eval)."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def run_pipeline_test(
    sopbench_data_dir: str = "/home/ubuntu/clawd/.tmp/SOPBench/data",
    output_dir: str = "/tmp/appleseed-flow-pipeline-test",
) -> dict[str, any]:
    """Run 5 tasks through the full pipeline and report results."""
    # Add appleseed-flow to path
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

    from engine.tools.bank import register_builtins
    from engine.compiler.bank_task_loader import SopBenchTaskLoader
    from engine.compiler.bank_sop import BankSopCompiler
    from engine.adapter.sopbench_adapter import SopBenchAdapter
    from engine.schema import validate_flow

    register_builtins()

    loader = SopBenchTaskLoader(sopbench_data_dir)
    compiler = BankSopCompiler()
    adapter = SopBenchAdapter()

    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Get 5 representative tasks
    sample = loader.get_sample_subset("bank", count=5, seed=42)

    results = {
        "total": len(sample),
        "compiled": 0,
        "validated": 0,
        "react_configured": 0,
        "fc_configured": 0,
        "errors": [],
    }

    for task_name, idx, instance in sample:
        task_label = f"{task_name}[{idx}]"
        try:
            # Step 1: Compile to appleseed-flow YAML
            flow_dict = compiler.compile_to_dict(instance, task_name=task_name)
            results["compiled"] += 1

            # Step 2: Validate schema
            validated = validate_flow(flow_dict)
            results["validated"] += 1

            # Step 3: Compile for react mode
            react_config = adapter.compile_for_sopbench(
                validated, mode="react"
            )
            assert react_config["instructions"]
            assert react_config["tools"]
            assert react_config["mode"] == "react"
            results["react_configured"] += 1

            # Step 4: Compile for fc mode
            fc_config = adapter.compile_for_sopbench(
                validated, mode="fc"
            )
            assert fc_config["mode"] == "fc"
            results["fc_configured"] += 1

            # Save artifacts
            out_path = Path(output_dir) / f"{task_label}.json"
            out_path.write_text(json.dumps({
                "task_name": task_name,
                "instance_index": idx,
                "flow_id": validated["flow"]["id"],
                "steps": len(validated["flow"]["steps"]),
                "react_tools": len(react_config["tools"]),
                "fc_tools": len(fc_config["tools"]),
                "react_instructions_len": len(react_config["instructions"]),
            }, indent=2))

            print(f"  ✅ {task_label}: {len(validated['flow']['steps'])} steps, "
                  f"{len(react_config['tools'])} tools")

        except Exception as exc:
            results["errors"].append(f"{task_label}: {exc}")
            print(f"  ❌ {task_label}: {exc}")

    # Summary
    print(f"\n{'='*50}")
    print(f"Pipeline Test Results:")
    print(f"  Total tasks:    {results['total']}")
    print(f"  Compiled:       {results['compiled']}/{results['total']}")
    print(f"  Validated:      {results['validated']}/{results['total']}")
    print(f"  React config:   {results['react_configured']}/{results['total']}")
    print(f"  FC config:      {results['fc_configured']}/{results['total']}")
    print(f"  Errors:         {len(results['errors'])}")
    if results["errors"]:
        for e in results["errors"]:
            print(f"    - {e}")

    return results


if __name__ == "__main__":
    run_pipeline_test()
