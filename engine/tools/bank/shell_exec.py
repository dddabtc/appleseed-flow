"""Tool: shell_exec — execute a shell command and capture output."""

from __future__ import annotations

import subprocess
import shlex
from typing import Any


def shell_exec(input_data: dict[str, Any]) -> dict[str, Any]:
    """Execute a shell command and return stdout, stderr, and exit code.

    Input:
        command (str): The shell command to execute.
        timeout (int): Timeout in seconds (default: 60).
        cwd (str): Working directory (optional).
        env (dict): Additional environment variables (optional).

    Output:
        stdout (str): Standard output.
        stderr (str): Standard error.
        exit_code (int): Process exit code.
        success (bool): True if exit_code == 0.
    """
    import os

    command = input_data.get("command", "")
    if not command:
        return {"stdout": "", "stderr": "No command provided", "exit_code": 1, "success": False}

    timeout = int(input_data.get("timeout", 60))
    cwd = input_data.get("cwd")
    extra_env = input_data.get("env", {})

    env = dict(os.environ)
    if isinstance(extra_env, dict):
        env.update(extra_env)

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
        )
        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
            "success": result.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": f"Command timed out after {timeout}s",
            "exit_code": -1,
            "success": False,
        }
    except Exception as exc:
        return {
            "stdout": "",
            "stderr": str(exc),
            "exit_code": -1,
            "success": False,
        }
