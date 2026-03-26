"""Tool: file_writer — write content to a file on disk."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def file_writer(input_data: dict[str, Any]) -> dict[str, Any]:
    """Write content to a file, creating parent directories as needed.

    Input:
        path (str): Path to the file to write.
        content (str): Content to write.
        encoding (str): Text encoding (default: utf-8).
        mode (str): 'write' (overwrite) or 'append' (default: write).

    Output:
        path (str): The path that was written.
        bytes_written (int): Number of bytes written.
        success (bool): True if write succeeded.
    """
    path_str = input_data.get("path", "")
    if not path_str:
        return {
            "path": "",
            "bytes_written": 0,
            "success": False,
            "error": "No path provided",
        }

    content = input_data.get("content", "")
    encoding = input_data.get("encoding", "utf-8")
    mode = input_data.get("mode", "write")

    path = Path(path_str)

    try:
        # Create parent directories
        path.parent.mkdir(parents=True, exist_ok=True)

        if mode == "append":
            with path.open("a", encoding=encoding) as f:
                f.write(content)
                bytes_written = f.tell()  # approximate
        else:
            path.write_text(content, encoding=encoding)
            bytes_written = len(content.encode(encoding))

        return {
            "path": str(path.resolve()),
            "bytes_written": bytes_written,
            "success": True,
        }
    except Exception as exc:
        return {
            "path": str(path),
            "bytes_written": 0,
            "success": False,
            "error": str(exc),
        }
