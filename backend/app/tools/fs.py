"""
Filesystem tools with sandbox enforcement.

This module provides safe file operations within the workspace sandbox,
with proper locking and validation.
"""

from __future__ import annotations

import functools
import logging
import re
import tempfile
from collections.abc import Callable, Coroutine, Iterator
from pathlib import Path
from typing import Any, TypeVar

import anyio
import attr
from filelock import FileLock
from more_itertools import chunked
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn

from backend.app.config import DEFAULT_MAX_SEARCH_MATCHES
from backend.app.deps import CodingDependencies
from backend.app.schemas import JsonList

logger = logging.getLogger(__name__)
console = Console()

# Hard limit to prevent resource exhaustion
MAX_SEARCH_MATCHES_LIMIT = 10000

# Type variable for async retry decorator
T = TypeVar("T")

# Exceptions that indicate transient failures and should be retried
# Note: IOError is an alias for OSError in Python 3.3+, so only OSError is included
TRANSIENT_IO_ERRORS = (
    OSError,
    BlockingIOError,
    TimeoutError,
)


def async_retry(
    tries: int = 3,
    delay: float = 1,
    backoff: float = 2,
    exceptions: type[BaseException] | tuple[type[BaseException], ...] = TRANSIENT_IO_ERRORS,
) -> Callable[[Callable[..., Coroutine[Any, Any, T]]], Callable[..., Coroutine[Any, Any, T]]]:
    """
    Async-compatible retry decorator for coroutines.

    Args:
        tries: Maximum number of attempts (default: 3)
        delay: Initial delay between retries in seconds (default: 1)
        backoff: Multiplier applied to delay between attempts (default: 2)
        exceptions: Exception type(s) to catch and retry on (default: TRANSIENT_IO_ERRORS)

    Returns:
        Decorated async function with retry logic

    Note:
        Only transient I/O errors are retried by default. Permanent errors like
        FileNotFoundError, ValueError, and PermissionError are NOT retried.
    """
    if tries < 1:
        raise ValueError("tries must be at least 1")

    def decorator(
        func: Callable[..., Coroutine[Any, Any, T]],
    ) -> Callable[..., Coroutine[Any, Any, T]]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> T:
            current_delay = delay
            last_exception: BaseException | None = None

            for attempt in range(tries):
                try:
                    return await func(*args, **kwargs)
                except exceptions as e:
                    # Don't retry on permanent errors (subclasses of OSError)
                    if isinstance(e, (FileNotFoundError, PermissionError, IsADirectoryError)):
                        raise

                    # Check if the exception was caused by a permanent encoding error
                    # UnicodeDecodeError is not in TRANSIENT_IO_ERRORS, but when wrapped
                    # in OSError by read_file, we need to detect it via the cause chain
                    if e.__cause__ is not None and isinstance(e.__cause__, UnicodeDecodeError):
                        raise

                    # Check for file size validation errors (permanent, not transient)
                    error_msg = str(e).lower()
                    if "too large" in error_msg:
                        raise

                    last_exception = e
                    if attempt < tries - 1:
                        logger.warning(
                            f"Retry {attempt + 1}/{tries} for {func.__name__}: {e}. "
                            f"Waiting {current_delay}s before next attempt."
                        )
                        await anyio.sleep(current_delay)
                        current_delay *= backoff

            # All retries exhausted, re-raise the last exception
            if last_exception is not None:
                raise last_exception
            # Safety net: this branch should be unreachable under current logic,
            # but is kept to guard against future changes that might violate
            # the invariant that last_exception is set before exiting the loop.
            raise RuntimeError("Unexpected error in retry logic")

        return wrapper

    return decorator


@async_retry(tries=3, delay=1, backoff=2)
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
        logger.info(
            "Read file",
            extra={
                "session_id": deps.session_id,
                "tool_name": "read_file",
                "filepath": file_path,
                "file_size_bytes": file_size,
            },
        )
        return content

    except UnicodeDecodeError as e:
        raise OSError(f"Cannot decode file as UTF-8: {file_path}") from e
    except Exception as e:
        logger.error(
            "Error reading file",
            extra={
                "session_id": deps.session_id,
                "tool_name": "read_file",
                "filepath": file_path,
                "error": str(e),
            },
        )
        raise


@async_retry(tries=3, delay=1, backoff=2)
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

        logger.info(
            "Wrote file",
            extra={
                "session_id": deps.session_id,
                "tool_name": "write_file",
                "filepath": file_path,
                "content_length": len(content),
                "reason": reason,
            },
        )
        return f"Successfully wrote {len(content)} characters to {file_path}"

    except Exception as e:
        logger.error(
            "Error writing file",
            extra={
                "session_id": deps.session_id,
                "tool_name": "write_file",
                "filepath": file_path,
                "error": str(e),
            },
        )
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

        logger.info(
            "Listed directory",
            extra={
                "session_id": deps.session_id,
                "tool_name": "list_files",
                "directory": directory,
                "item_count": len(results),
            },
        )
        return sorted(results)

    except Exception as e:
        logger.error(
            "Error listing directory",
            extra={
                "session_id": deps.session_id,
                "tool_name": "list_files",
                "directory": directory,
                "error": str(e),
            },
        )
        raise


@attr.define
class SearchMatch:
    """A single search result match."""

    file_path: str
    line_number: int
    line_content: str


@async_retry(tries=3, delay=1, backoff=2)
async def apply_patch(deps: CodingDependencies, file_path: str, patch: str, reason: str) -> str:
    """
    Apply a unified diff patch to a file atomically.

    Args:
        deps: Workspace dependencies and configuration
        file_path: Path to file relative to workspace_root
        patch: Unified diff patch content
        reason: Explanation for the patch operation

    Returns:
        Success message

    Raises:
        ValueError: If path is outside workspace or patch is invalid
        FileNotFoundError: If file does not exist
        OSError: If file cannot be patched
    """
    try:
        # Validate path is within workspace
        safe_path = deps.resolve_safe_path(file_path)

        # Check if file exists
        if not safe_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")

        if not safe_path.is_file():
            raise ValueError(f"Path is not a file: {file_path}")

        # Read original content
        original_content = await anyio.Path(safe_path).read_text(encoding="utf-8")
        original_lines = original_content.splitlines(keepends=True)

        # Parse and apply the patch
        patched_lines = _apply_unified_diff(original_lines, patch)

        # Join patched lines back together
        patched_content = "".join(patched_lines)

        # Use file locking for concurrent write protection
        lock_path = safe_path.with_suffix(safe_path.suffix + ".lock")

        def _write_with_lock() -> None:
            """Write patched content atomically with lock."""
            with FileLock(str(lock_path), timeout=30):
                # Write to temp file first
                temp_fd, temp_path = tempfile.mkstemp(
                    dir=safe_path.parent, prefix=f".{safe_path.name}.", suffix=".tmp"
                )
                try:
                    # Write content to temp file
                    with open(temp_fd, "w", encoding="utf-8") as f:
                        f.write(patched_content)

                    # Atomically rename temp file to target
                    Path(temp_path).replace(safe_path)
                except Exception:
                    # Clean up temp file on error
                    Path(temp_path).unlink(missing_ok=True)
                    raise

        # Offload blocking operations to worker thread
        await anyio.to_thread.run_sync(_write_with_lock)

        logger.info(
            "Applied patch",
            extra={
                "session_id": deps.session_id,
                "tool_name": "apply_patch",
                "filepath": file_path,
                "patched_content_length": len(patched_content),
                "reason": reason,
            },
        )

        return f"Successfully applied patch to {file_path} ({len(patched_content)} chars)"

    except Exception as e:
        logger.error(
            "Error applying patch",
            extra={
                "session_id": deps.session_id,
                "tool_name": "apply_patch",
                "filepath": file_path,
                "error": str(e),
            },
        )
        raise


def _apply_unified_diff(original_lines: list[str], patch: str) -> list[str]:
    """
    Apply a unified diff patch to lines of content.

    Args:
        original_lines: Original file lines with line endings
        patch: Unified diff patch content

    Returns:
        Patched lines

    Raises:
        ValueError: If patch is invalid or cannot be applied
    """
    patch_lines = patch.splitlines()
    if not patch_lines:
        raise ValueError("Empty patch")

    result = list(original_lines)

    i = 0
    while i < len(patch_lines):
        line = patch_lines[i]

        # Find hunk header (e.g., "@@ -1,5 +1,6 @@")
        if line.startswith("@@"):
            match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if not match:
                raise ValueError(f"Invalid hunk header: {line}")

            line_num = int(match.group(1))
            if line_num < 1:
                raise ValueError(f"Invalid patch: line numbers must be >= 1, got {line_num}")
            old_start = line_num - 1  # Convert to 0-indexed

            # Extract hunk content
            i += 1
            hunk_old_lines: list[str] = []
            hunk_new_lines: list[str] = []

            while i < len(patch_lines) and not patch_lines[i].startswith("@@"):
                hunk_line = patch_lines[i]

                if hunk_line.startswith("-"):
                    # Line to remove
                    hunk_old_lines.append(hunk_line[1:] + "\n")
                elif hunk_line.startswith("+"):
                    # Line to add
                    hunk_new_lines.append(hunk_line[1:] + "\n")
                elif hunk_line.startswith(" "):
                    # Context line (unchanged)
                    content = hunk_line[1:] + "\n"
                    hunk_old_lines.append(content)
                    hunk_new_lines.append(content)
                elif hunk_line.strip() == "":
                    # Empty context line
                    hunk_old_lines.append("\n")
                    hunk_new_lines.append("\n")

                i += 1

            # Validate that old lines match
            if old_start + len(hunk_old_lines) > len(result):
                raise ValueError(
                    f"Patch extends beyond file (line {old_start + len(hunk_old_lines)})"
                )

            # Validate that patch content matches current file content
            current_segment = result[old_start : old_start + len(hunk_old_lines)]
            if current_segment != hunk_old_lines:
                raise ValueError(f"Patch hunk does not match file content at line {old_start + 1}")

            # Replace old lines with new lines
            result[old_start : old_start + len(hunk_old_lines)] = hunk_new_lines
        else:
            i += 1

    return result


@async_retry(tries=3, delay=1, backoff=2)
async def _read_file_content(file_path: Path) -> str:
    """
    Read file content with retry for transient failures.

    Args:
        file_path: Path to the file to read

    Returns:
        File contents as string

    Raises:
        UnicodeDecodeError: If file cannot be decoded as UTF-8 (NOT retried - permanent error)
        OSError: If file cannot be read after all retry attempts
    """
    return await anyio.Path(file_path).read_text(encoding="utf-8")


def _iter_matching_files(safe_path: Path, file_glob: str) -> Iterator[Path]:
    """
    Generator that yields files matching the glob pattern.

    Uses generator pattern to avoid loading all file paths into memory at once.
    This is more memory efficient for large codebases.

    Args:
        safe_path: Base path to search in
        file_glob: Glob pattern for files to match

    Yields:
        Path objects for each matching file
    """
    for file_path in safe_path.glob(file_glob):
        if file_path.is_file():
            yield file_path


# Batch size for processing files in chunks
# 10 files per batch provides good balance between memory efficiency and I/O throughput
_FILE_BATCH_SIZE = 10


async def search_files(
    deps: CodingDependencies,
    pattern: str,
    directory: str = ".",
    file_glob: str = "**/*",
    max_matches: int = DEFAULT_MAX_SEARCH_MATCHES,
    show_progress: bool = False,
) -> JsonList:
    """
    Search for pattern in files recursively.

    Uses generator-based file iteration with batch processing via more_itertools.chunked()
    for memory efficiency. Early terminates when max_matches is reached without loading
    all file paths into memory.

    Args:
        deps: Workspace dependencies and configuration
        pattern: Regular expression pattern to search for
        directory: Directory to search relative to workspace_root
        file_glob: Glob pattern for files to search (default: all files)
        max_matches: Maximum number of matches to return (default: 100, max: 10000)
        show_progress: Whether to display rich progress bar (default: False)

    Returns:
        List of match dictionaries with file_path, line_number, and line_content

    Raises:
        ValueError: If path is outside workspace, pattern is invalid, or max_matches out of range
        NotADirectoryError: If path is not a directory

    Note:
        Complex regex patterns may cause performance issues. Avoid patterns with
        catastrophic backtracking (e.g., (a+)+b).
    """
    try:
        # Validate max_matches to prevent resource exhaustion
        if max_matches < 1 or max_matches > MAX_SEARCH_MATCHES_LIMIT:
            raise ValueError(
                f"max_matches must be between 1 and {MAX_SEARCH_MATCHES_LIMIT}, got {max_matches}"
            )

        # Validate path is within workspace
        safe_path = deps.resolve_safe_path(directory)

        if not safe_path.exists():
            raise FileNotFoundError(f"Directory not found: {directory}")

        if not safe_path.is_dir():
            raise NotADirectoryError(f"Path is not a directory: {directory}")

        # Compile regex pattern
        try:
            regex = re.compile(pattern)
        except re.error as e:
            raise ValueError(f"Invalid regex pattern: {pattern}") from e

        # Search files
        matches: JsonList = []
        files_processed = 0

        # Generator - no memory allocation until needed
        file_paths = _iter_matching_files(safe_path, file_glob)

        # Wrap search logic in progress bar if requested
        if show_progress:
            # Collect files for progress tracking
            # Note: This loads all file paths into memory but provides better UX
            file_list = list(file_paths)
            
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
                console=console,
            ) as progress:
                task = progress.add_task(
                    f"Searching for '{pattern}'",
                    total=len(file_list),
                )
                
                for batch in chunked(file_list, _FILE_BATCH_SIZE):
                    for file_path in batch:
                        # Early termination when max reached
                        if len(matches) >= max_matches:
                            progress.update(task, completed=len(file_list))
                            logger.info(
                                "Searched files (stopped early at max_matches)",
                                extra={
                                    "session_id": deps.session_id,
                                    "tool_name": "search_files",
                                    "directory": directory,
                                    "pattern": pattern,
                                    "match_count": len(matches),
                                    "files_processed": files_processed,
                                    "early_termination": True,
                                },
                            )
                            return matches

                        files_processed += 1
                        progress.update(task, advance=1)

                        try:
                            # Skip if file is too large
                            file_size = file_path.stat().st_size
                            if file_size > deps.max_file_size_bytes:
                                logger.debug(
                                    "Skipping large file",
                                    extra={
                                        "session_id": deps.session_id,
                                        "tool_name": "search_files",
                                        "filepath": str(file_path),
                                        "reason": "file_too_large",
                                    },
                                )
                                continue

                            # Read file content with retry for transient failures
                            content = await _read_file_content(file_path)

                            # Search each line
                            for line_num, line in enumerate(content.splitlines(), start=1):
                                if len(matches) >= max_matches:
                                    progress.update(task, completed=len(file_list))
                                    logger.info(
                                        "Searched files (stopped early at max_matches)",
                                        extra={
                                            "session_id": deps.session_id,
                                            "tool_name": "search_files",
                                            "directory": directory,
                                            "pattern": pattern,
                                            "match_count": len(matches),
                                            "files_processed": files_processed,
                                            "early_termination": True,
                                        },
                                    )
                                    return matches

                                if regex.search(line):
                                    relative_path = file_path.relative_to(deps.workspace_root)
                                    matches.append(
                                        {
                                            "file_path": str(relative_path),
                                            "line_number": line_num,
                                            "line_content": line.strip(),
                                        }
                                    )

                        except (UnicodeDecodeError, OSError) as e:
                            # Skip files that can't be read as text
                            logger.debug(
                                "Skipping file",
                                extra={
                                    "session_id": deps.session_id,
                                    "tool_name": "search_files",
                                    "filepath": str(file_path),
                                    "reason": "read_error",
                                    "error": str(e),
                                },
                            )
                            continue
        else:
            # Original behavior without progress tracking
            # Process in batches for efficient I/O
            for batch in chunked(file_paths, _FILE_BATCH_SIZE):
                for file_path in batch:
                    # Early termination when max reached
                    if len(matches) >= max_matches:
                        logger.info(
                            "Searched files (stopped early at max_matches)",
                            extra={
                                "session_id": deps.session_id,
                                "tool_name": "search_files",
                                "directory": directory,
                                "pattern": pattern,
                                "match_count": len(matches),
                                "files_processed": files_processed,
                                "early_termination": True,
                            },
                        )
                        return matches

                    files_processed += 1

                    try:
                        # Skip if file is too large
                        file_size = file_path.stat().st_size
                        if file_size > deps.max_file_size_bytes:
                            logger.debug(
                                "Skipping large file",
                                extra={
                                    "session_id": deps.session_id,
                                    "tool_name": "search_files",
                                    "filepath": str(file_path),
                                    "reason": "file_too_large",
                                },
                            )
                            continue

                        # Read file content with retry for transient failures
                        content = await _read_file_content(file_path)

                        # Search each line
                        for line_num, line in enumerate(content.splitlines(), start=1):
                            if len(matches) >= max_matches:
                                logger.info(
                                    "Searched files (stopped early at max_matches)",
                                    extra={
                                        "session_id": deps.session_id,
                                        "tool_name": "search_files",
                                        "directory": directory,
                                        "pattern": pattern,
                                        "match_count": len(matches),
                                        "files_processed": files_processed,
                                        "early_termination": True,
                                    },
                                )
                                return matches

                            if regex.search(line):
                                relative_path = file_path.relative_to(deps.workspace_root)
                                matches.append(
                                    {
                                        "file_path": str(relative_path),
                                        "line_number": line_num,
                                        "line_content": line.strip(),
                                    }
                                )

                    except (UnicodeDecodeError, OSError) as e:
                        # Skip files that can't be read as text
                        logger.debug(
                            "Skipping file",
                            extra={
                                "session_id": deps.session_id,
                                "tool_name": "search_files",
                                "filepath": str(file_path),
                                "reason": "read_error",
                                "error": str(e),
                            },
                        )
                        continue

        logger.info(
            "Searched files",
            extra={
                "session_id": deps.session_id,
                "tool_name": "search_files",
                "directory": directory,
                "pattern": pattern,
                "match_count": len(matches),
                "files_processed": files_processed,
            },
        )
        return matches

    except Exception as e:
        logger.error(
            "Error searching files",
            extra={
                "session_id": deps.session_id,
                "tool_name": "search_files",
                "directory": directory,
                "error": str(e),
            },
        )
        raise
