#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
WORKSPACE_FILE="${ROOT_DIR}/appleseed-workspace.code-workspace"
SIBLING_DIR="$(cd "${ROOT_DIR}/.." && pwd)"
PRACTICAL_DIR="${SIBLING_DIR}/practical-autoresearch"

echo "==> Appleseed Flow macOS bootstrap"
echo "Root: ${ROOT_DIR}"

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required. Install it first (for example: brew install python)."
  exit 1
fi

if [ ! -d "${PRACTICAL_DIR}" ]; then
  if [ -n "${PRACTICAL_AUTORESEARCH_REPO:-}" ]; then
    echo "==> Cloning practical-autoresearch into sibling directory"
    git clone "${PRACTICAL_AUTORESEARCH_REPO}" "${PRACTICAL_DIR}"
  else
    echo "==> practical-autoresearch not found at ${PRACTICAL_DIR}"
    echo "Set PRACTICAL_AUTORESEARCH_REPO to auto-clone, or clone manually."
  fi
fi

if [ ! -d "${ROOT_DIR}/.venv" ]; then
  echo "==> Creating virtual environment"
  python3 -m venv "${ROOT_DIR}/.venv"
fi

echo "==> Installing Python dependencies"
"${ROOT_DIR}/.venv/bin/python" -m pip install --upgrade pip
"${ROOT_DIR}/.venv/bin/python" -m pip install -r "${ROOT_DIR}/requirements.txt"

echo "==> Environment setup hint"
echo "Export your keys before running experiments:"
echo "  export OPENAI_API_KEY=\"<your_primary_key>\""
echo "  export OPENAI_API_KEY_FALLBACK=\"<your_fallback_key>\""

if command -v cursor >/dev/null 2>&1; then
  echo "==> Opening workspace via Cursor CLI"
  cursor "${WORKSPACE_FILE}"
else
  echo "==> Cursor CLI not found. Opening app directly."
  open -a Cursor "${WORKSPACE_FILE}" || true
  echo "If Cursor did not open, install the 'cursor' command from Cursor Command Palette."
fi

echo "==> Done"
