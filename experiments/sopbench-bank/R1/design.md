# R1 design

Updated engine/sopbench/compiler.py to guarantee user_goal is present in available_tools even if filtered DAG tool lists or schema-format mismatches would otherwise drop it. Added BANK_TOOLS fallback lookup and removed ad-hoc special-case hacks.
