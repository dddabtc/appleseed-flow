"""Register built-in tool handlers in the global registry."""

from __future__ import annotations

from engine.tools.registry import ToolDefinition, register_tool


def register_builtins() -> None:
    """Register shell_exec, file_reader, file_writer in the global registry."""

    from engine.tools.bank.shell_exec import shell_exec
    from engine.tools.bank.file_reader import file_reader
    from engine.tools.bank.file_writer import file_writer
    from engine.tools.bank.domain_tools import register_bank_tools

    register_tool(
        "shell_exec",
        shell_exec,
        ToolDefinition(
            id="shell_exec",
            name="Shell Execute",
            description="Execute a shell command and capture stdout/stderr/exit_code",
            input_schema={
                "command": {"type": "string", "required": True},
                "timeout": {"type": "integer", "default": 60},
                "cwd": {"type": "string"},
            },
            output_schema={
                "stdout": {"type": "string"},
                "stderr": {"type": "string"},
                "exit_code": {"type": "integer"},
                "success": {"type": "boolean"},
            },
        ),
    )

    register_tool(
        "file_reader",
        file_reader,
        ToolDefinition(
            id="file_reader",
            name="File Reader",
            description="Read a file from disk and return its contents",
            input_schema={
                "path": {"type": "string", "required": True},
                "encoding": {"type": "string", "default": "utf-8"},
            },
            output_schema={
                "content": {"type": "string"},
                "path": {"type": "string"},
                "size_bytes": {"type": "integer"},
                "success": {"type": "boolean"},
            },
        ),
    )

    register_tool(
        "file_writer",
        file_writer,
        ToolDefinition(
            id="file_writer",
            name="File Writer",
            description="Write content to a file, creating parent dirs as needed",
            input_schema={
                "path": {"type": "string", "required": True},
                "content": {"type": "string", "required": True},
                "encoding": {"type": "string", "default": "utf-8"},
                "mode": {"type": "string", "enum": ["write", "append"], "default": "write"},
            },
            output_schema={
                "path": {"type": "string"},
                "bytes_written": {"type": "integer"},
                "success": {"type": "boolean"},
            },
        ),
    )

    # Bank-domain tools (stubs)
    register_bank_tools()
