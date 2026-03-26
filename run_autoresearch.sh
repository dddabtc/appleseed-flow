#!/bin/bash
# Autoresearch SOPBench evaluation — convenience wrapper
set -euo pipefail
cd /home/ubuntu/clawd/atlas-flow
source .venv/bin/activate 2>/dev/null || true
exec python -m engine.autoresearch.run_autoresearch "$@"
