"""
Filesystem tools with sandbox enforcement.

This module provides safe file operations within the workspace sandbox,
with proper locking and validation.
"""

from __future__ import annotations

import logging

import anyio
from filelock import FileLock

from backend.app.deps import CodingDependencies

logger = logging.getLogger(__name__)


async def read_file(deps: CodingDependencies, file_path: str) -> str:
    """
    Read file contents safely within workspace.

    Args:
        deps: Workspace dependencies and configuration
        file_path: Path to file relative to workspace_root

    Returns:
        File contents as string

    Raises:
        ValueError: If path is outside workspace
        FileNotFoundError: If file does not exist
        OSError: If file is too large or cannot be read
    """
    try:
        # Validate path is within workspace
        safe_path = deps.resolve_safe_path(file_path)

        # Check if file exists
        if not safe_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if not safe_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")

        # Check file size
        file_size = safe_path.stat().st_size
        if file_size > deps.max_file_size_bytes:
            raise OSError(f"File too large: {file_size} bytes (max: {deps.max_file_size_bytes})")

        # Read file asynchronously
        content = await anyio.Path(safe_path).read_text(encoding="utf-8")
        logger.info(f"Read file: {file_path} ({file_size} bytes)")
        return content

    except UnicodeDecodeError as e:
        raise OSError(f"Cannot decode file as UTF-8: {file_path}") from e
    except Exception as e:
        logger.error(f"Error reading file {file_path}: {e}")
        raise


async def write_file(deps: CodingDependencies, file_path: str, content: str, reason: str) -> str:
    """
    Write content to file within workspace.

    Args:
        deps: Workspace dependencies and configuration
        file_path: Path to file relative to workspace_root
        content: Content to write
        reason: Explanation for the write operation

    Returns:
        Success message

    Raises:
        ValueError: If path is outside workspace
        OSError: If file cannot be written
    """
    try:
        # Validate path is within workspace
        safe_path = deps.resolve_safe_path(file_path)

        # Create parent directories if needed
        safe_path.parent.mkdir(parents=True, exist_ok=True)

        # Use file locking for concurrent write protection
        lock_path = safe_path.with_suffix(safe_path.suffix + ".lock")

        def _write_with_lock() -> None:
            # This runs in a worker thread to avoid blocking the event loop
            with FileLock(str(lock_path), timeout=30):
                safe_path.write_text(content, encoding="utf-8")

        # Offload blocking lock acquisition and write to a worker thread
        await anyio.to_thread.run_sync(_write_with_lock)

        logger.info(f"Wrote file: {file_path} ({len(content)} chars) - Reason: {reason}")
        return f"Successfully wrote {len(content)} characters to {file_path}"

    except Exception as e:
        logger.error(f"Error writing file {file_path}: {e}")
        raise


async def list_files(deps: CodingDependencies, directory: str = ".") -> list[str]:
    """
    List files in directory within workspace.

    Args:
        deps: Workspace dependencies and configuration
        directory: Directory path relative to workspace_root

    Returns:
        List of relative paths from workspace_root

    Raises:
        ValueError: If path is outside workspace
        NotADirectoryError: If path is not a directory
    """
    try:
        # Validate path is within workspace
        safe_path = deps.resolve_safe_path(directory)

        if not safe_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")

        if not safe_path.is_dir():
            raise NotADirectoryError(f"Path is not a directory: {directory}")

        # List all files and directories
        results: list[str] = []
        async_path = anyio.Path(safe_path)

        async for item in async_path.iterdir():
            # Get relative path from workspace_root
            relative = item.relative_to(deps.workspace_root)
            results.append(str(relative))

        logger.info(f"Listed directory: {directory} ({len(results)} items)")
        return sorted(results)

    except Exception as e:
        logger.error(f"Error listing directory {directory}: {e}")
        raise
