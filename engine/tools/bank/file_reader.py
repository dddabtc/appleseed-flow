"""Tool: file_reader — read a file from disk."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def file_reader(input_data: dict[str, Any]) -> dict[str, Any]:
    """Read a file and return its contents.

    Input:
        path (str): Path to the file to read.
        encoding (str): Text encoding (default: utf-8).

    Output:
        content (str): File contents as text.
        path (str): The path that was read.
        size_bytes (int): File size in bytes.
        success (bool): True if read succeeded.
    """
    path_str = input_data.get("path", "")
    if not path_str:
        return {
            "content": "",
            "path": "",
            "size_bytes": 0,
            "success": False,
            "error": "No path provided",
        }

    encoding = input_data.get("encoding", "utf-8")
    path = Path(path_str)

    try:
        if not path.exists():
            return {
                "content": "",
                "path": str(path),
                "size_bytes": 0,
                "success": False,
                "error": f"File not found: {path}",
            }

        content = path.read_text(encoding=encoding)
        size = path.stat().st_size

        return {
            "content": content,
            "path": str(path.resolve()),
            "size_bytes": size,
            "success": True,
        }
    except Exception as exc:
        return {
            "content": "",
            "path": str(path),
            "size_bytes": 0,
            "success": False,
            "error": str(exc),
        }
