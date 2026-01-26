"""
Git tools for repository status and diff operations.

This module provides safe git command execution with workspace validation
and structured result handling.
"""

from __future__ import annotations

import asyncio
import functools
import logging
from collections.abc import Callable
from typing import Any

import anyio
import attr
from cachetools import TTLCache
from cachetools.keys import hashkey

from backend.app.config import DEFAULT_GIT_CACHE_MAXSIZE, DEFAULT_GIT_CACHE_TTL_SEC
from backend.app.deps import CodingDependencies

logger = logging.getLogger(__name__)

# Module-level cache for git status (uses config module defaults)
_git_status_cache: TTLCache[tuple[Any, ...], Any] = TTLCache(
    maxsize=DEFAULT_GIT_CACHE_MAXSIZE,
    ttl=DEFAULT_GIT_CACHE_TTL_SEC,
)

# Lock for async-safe cache access (coordinates coroutines on the same event loop)
_git_status_cache_lock = asyncio.Lock()


def _async_cached(
    cache: TTLCache[tuple[Any, ...], Any],
    key: Callable[..., tuple[Any, ...]],
    lock: asyncio.Lock,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Decorator for caching async functions with TTLCache using single-flight pattern.

    The standard cachetools @cached decorator caches the coroutine object,
    not the result. This decorator properly caches the awaited result.

    Uses an asyncio.Lock and single-flight pattern to prevent duplicate work:
    when multiple coroutines request the same key concurrently, only one
    executes the function while others wait for and share the result.

    Note: Cached objects are returned directly (not copied). If you need to
    modify returned data, make a copy first to avoid corrupting the cache.

    Args:
        cache: TTLCache instance to use for caching
        key: Function to generate cache key from arguments
        lock: asyncio.Lock for async-safe access

    Returns:
        Decorated async function with caching
    """
    # Track in-flight computations per key to ensure single-flight behavior
    in_flight: dict[tuple[Any, ...], asyncio.Future[Any]] = {}

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            k = key(*args, **kwargs)

            # First, attempt to get a cached value or join an in-flight computation
            async with lock:
                try:
                    return cache[k]
                except KeyError:
                    # No cached value; check if there is an in-flight computation
                    fut = in_flight.get(k)
                    if fut is None:
                        # This caller becomes the leader for this key
                        loop = asyncio.get_running_loop()
                        fut = loop.create_future()
                        in_flight[k] = fut
                        is_leader = True
                    else:
                        # Another coroutine is already computing this key
                        is_leader = False

            if not is_leader:
                # Follower: wait for the in-flight computation to complete
                return await fut

            # Leader: execute the function outside the lock to avoid blocking others
            try:
                result = await func(*args, **kwargs)
            except Exception as exc:
                # On error, propagate the exception to any waiters and clean up
                async with lock:
                    if not fut.done():
                        fut.set_exception(exc)
                    in_flight.pop(k, None)
                raise
            else:
                # On success, store in cache, fulfill the future, and clean up
                async with lock:
                    cache[k] = result
                    if not fut.done():
                        fut.set_result(result)
                    in_flight.pop(k, None)
                return result

        return wrapper

    return decorator


__all__ = ["GitStatus", "git_status", "git_diff"]


@attr.define
class GitStatus:
    """Structured result of git status command."""

    is_repository: bool
    changed: list[str] = attr.field(factory=list)
    staged: list[str] = attr.field(factory=list)
    untracked: list[str] = attr.field(factory=list)
    error: str | None = None


def _parse_porcelain_status(output: str) -> tuple[list[str], list[str], list[str]]:
    """
    Parse git status --porcelain=v1 output.

    Format: XY filename
    - X: index status (staged changes)
    - Y: worktree status (unstaged changes)
    - Space at position 2 separates status from filename

    Status codes:
    - ' ' = unmodified
    - M = modified
    - A = added
    - D = deleted
    - R = renamed (format: "R  old.py -> new.py")
    - C = copied
    - U = unmerged
    - ? = untracked (always "??")

    Special cases:
    - Renamed: "R  old -> new" (uses new path)
    - Copied: "C  orig -> copy" (uses copy path)
    - Both modified: "MM file" (appears in both staged and changed)

    Limitations:
    - Unmerged files (UU, AA, DD) are classified as changed, not specially handled

    Args:
        output: Output from git status --porcelain

    Returns:
        Tuple of (staged, changed, untracked) file lists.
        Note: This order is different from the GitStatus dataclass field order
        (changed, staged, untracked); callers should always unpack explicitly
        and/or pass values by name rather than relying on positional matching.

    Raises:
        ValueError: If output format is invalid (missing space at position 2)
    """
    staged: list[str] = []
    changed: list[str] = []
    untracked: list[str] = []

    for line_num, line in enumerate(output.splitlines(), start=1):
        if not line or not line.strip():
            continue

        # Validate minimum line length (XY + space + at least 1 char filename)
        if len(line) < 4:
            logger.warning(
                "Skipping malformed git status line",
                extra={
                    "line_num": line_num,
                    "line": line,
                    "reason": "too_short",
                },
            )
            continue

        # Validate format: position 2 must be a space
        if line[2] != " ":
            raise ValueError(
                f"Invalid git status format at line {line_num}: "
                f"expected space at position 2, got {line[2]!r} in {line!r}"
            )

        index_status = line[0]
        worktree_status = line[1]
        filepath = line[3:]

        # Handle renamed/copied files: "R  old.py -> new.py" or "C  orig -> copy"
        # Note: R/C status only appears in index position (first char), never worktree
        if index_status in ("R", "C"):
            if " -> " in filepath:
                # Use the new/destination path
                filepath = filepath.split(" -> ", 1)[1]
            else:
                logger.warning(
                    "Rename/copy status missing separator",
                    extra={
                        "line_num": line_num,
                        "line": line,
                        "reason": "missing_arrow_separator",
                    },
                )

        # Classify by status
        if index_status == "?" and worktree_status == "?":
            # Untracked files (always "??")
            untracked.append(filepath)
        else:
            # Staged changes (index has modifications)
            if index_status not in (" ", "?"):
                staged.append(filepath)
            # Working tree changes (unstaged modifications)
            if worktree_status not in (" ", "?"):
                changed.append(filepath)

    return staged, changed, untracked


@_async_cached(
    _git_status_cache,
    key=lambda deps, cwd=".": hashkey(str(deps.workspace_root), cwd),
    lock=_git_status_cache_lock,
)
async def git_status(
    deps: CodingDependencies,
    cwd: str = ".",
) -> GitStatus:
    """
    Get git repository status (cached for 5 seconds).

    Executes `git status --porcelain` to get machine-readable status and
    returns structured information about changed, staged, and untracked files.

    Results are cached for 5 seconds based on workspace_root and cwd to
    prevent redundant subprocess calls during agent operations.

    Args:
        deps: Workspace dependencies and configuration
        cwd: Working directory relative to workspace_root

    Returns:
        GitStatus with structured information about repository state
    """
    # Validate working directory is within workspace
    try:
        safe_cwd = deps.resolve_safe_path(cwd)
        if not safe_cwd.is_dir():
            logger.error(
                "Working directory is not a directory",
                extra={
                    "session_id": deps.session_id,
                    "tool_name": "git_status",
                    "cwd": cwd,
                    "reason": "not_a_directory",
                },
            )
            return GitStatus(
                is_repository=False,
                error=f"Working directory is not a directory: {cwd}",
            )
    except ValueError as e:
        logger.error(
            "Invalid working directory",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_status",
                "cwd": cwd,
                "error": str(e),
            },
        )
        return GitStatus(
            is_repository=False,
            error=str(e),
        )

    logger.info(
        "Getting git status",
        extra={
            "session_id": deps.session_id,
            "tool_name": "git_status",
            "cwd": cwd,
        },
    )

    try:
        process = await anyio.run_process(
            ["git", "status", "--porcelain"],
            cwd=safe_cwd,
            check=False,
        )

        if process.returncode != 0:
            stderr = process.stderr.decode("utf-8", errors="replace")
            logger.warning(
                "Git status failed",
                extra={
                    "session_id": deps.session_id,
                    "tool_name": "git_status",
                    "cwd": cwd,
                    "stderr": stderr,
                },
            )

            # Check if it's because we're not in a git repository
            if "not a git repository" in stderr.lower():
                return GitStatus(
                    is_repository=False,
                    error="Not a git repository",
                )

            return GitStatus(
                is_repository=False,
                error=f"Git command failed: {stderr}",
            )

        stdout = process.stdout.decode("utf-8", errors="replace")
        staged, changed, untracked = _parse_porcelain_status(stdout)

        logger.info(
            "Git status retrieved",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_status",
                "cwd": cwd,
                "staged_count": len(staged),
                "changed_count": len(changed),
                "untracked_count": len(untracked),
            },
        )

        return GitStatus(
            is_repository=True,
            staged=staged,
            changed=changed,
            untracked=untracked,
        )

    except Exception as e:
        logger.exception(
            "Error executing git status",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_status",
                "cwd": cwd,
            },
        )
        return GitStatus(
            is_repository=False,
            error=f"Execution error: {str(e)}",
        )


async def git_diff(
    deps: CodingDependencies,
    cwd: str = ".",
    ref1: str | None = None,
    ref2: str | None = None,
    file_path: str | None = None,
) -> str:
    """
    Get git diff output.

    By default, shows uncommitted changes (both staged and unstaged).
    Can also compare between specific refs.

    Args:
        deps: Workspace dependencies and configuration
        cwd: Working directory relative to workspace_root
        ref1: First ref to compare (e.g., "HEAD", "main", commit hash)
        ref2: Second ref to compare (optional, defaults to working tree)
        file_path: Specific file to diff (optional)

    Returns:
        Diff output as string, or error message

    Raises:
        ValueError: If working directory is outside workspace
    """
    # Validate working directory is within workspace
    safe_cwd = deps.resolve_safe_path(cwd)
    if not safe_cwd.is_dir():
        error_msg = f"Working directory is not a directory: {cwd}"
        logger.error(
            "Working directory is not a directory",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_diff",
                "cwd": cwd,
            },
        )
        return f"Error: {error_msg}"

    # Build git diff command
    cmd = ["git", "diff"]

    # Add refs if specified
    if ref1:
        cmd.append(ref1)
        if ref2:
            cmd.append(ref2)
    else:
        # Show both staged and unstaged changes by default
        # First get staged changes with --cached
        # Then we'll get unstaged changes separately and combine
        pass

    # Add file path if specified
    if file_path:
        cmd.append("--")
        cmd.append(file_path)

    logger.info(
        "Getting git diff",
        extra={
            "session_id": deps.session_id,
            "tool_name": "git_diff",
            "cwd": cwd,
            "command": " ".join(cmd),
            "ref1": ref1,
            "ref2": ref2,
            "filepath": file_path,
        },
    )

    try:
        # If no refs specified, get both staged and unstaged changes
        if not ref1:
            # Get staged changes
            staged_cmd = ["git", "diff", "--cached"]
            if file_path:
                staged_cmd.extend(["--", file_path])

            staged_process = await anyio.run_process(
                staged_cmd,
                cwd=safe_cwd,
                check=False,
            )

            # Get unstaged changes
            unstaged_cmd = ["git", "diff"]
            if file_path:
                unstaged_cmd.extend(["--", file_path])

            unstaged_process = await anyio.run_process(
                unstaged_cmd,
                cwd=safe_cwd,
                check=False,
            )

            staged_stdout = staged_process.stdout.decode("utf-8", errors="replace")
            unstaged_stdout = unstaged_process.stdout.decode("utf-8", errors="replace")

            # Check for errors
            if staged_process.returncode != 0:
                stderr = staged_process.stderr.decode("utf-8", errors="replace")
                if "not a git repository" in stderr.lower():
                    logger.warning(
                        "Not a git repository",
                        extra={
                            "session_id": deps.session_id,
                            "tool_name": "git_diff",
                            "cwd": cwd,
                        },
                    )
                    return "Error: Not a git repository"
                logger.error(
                    "Git diff --cached failed",
                    extra={
                        "session_id": deps.session_id,
                        "tool_name": "git_diff",
                        "cwd": cwd,
                        "stderr": stderr,
                    },
                )
                return f"Error: {stderr}"

            if unstaged_process.returncode != 0:
                stderr = unstaged_process.stderr.decode("utf-8", errors="replace")
                logger.error(
                    "Git diff failed",
                    extra={
                        "session_id": deps.session_id,
                        "tool_name": "git_diff",
                        "cwd": cwd,
                        "stderr": stderr,
                    },
                )
                return f"Error: {stderr}"

            # Combine results
            result_parts = []
            if staged_stdout.strip():
                result_parts.append("=== Staged Changes ===\n")
                result_parts.append(staged_stdout)
            if unstaged_stdout.strip():
                if result_parts:
                    result_parts.append("\n")
                result_parts.append("=== Unstaged Changes ===\n")
                result_parts.append(unstaged_stdout)

            if not result_parts:
                return "No changes to show"

            return "".join(result_parts)

        # Execute single diff command with refs
        process = await anyio.run_process(
            cmd,
            cwd=safe_cwd,
            check=False,
        )

        if process.returncode != 0:
            stderr = process.stderr.decode("utf-8", errors="replace")
            if "not a git repository" in stderr.lower():
                logger.warning(
                    "Not a git repository",
                    extra={
                        "session_id": deps.session_id,
                        "tool_name": "git_diff",
                        "cwd": cwd,
                    },
                )
                return "Error: Not a git repository"
            logger.error(
                "Git diff failed",
                extra={
                    "session_id": deps.session_id,
                    "tool_name": "git_diff",
                    "cwd": cwd,
                    "stderr": stderr,
                },
            )
            return f"Error: {stderr}"

        stdout = process.stdout.decode("utf-8", errors="replace")

        if not stdout.strip():
            return "No changes to show"

        logger.info(
            "Git diff returned",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_diff",
                "cwd": cwd,
                "output_bytes": len(stdout),
            },
        )
        return stdout

    except ValueError as e:
        logger.error(
            "Path validation error",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_diff",
                "cwd": cwd,
                "error": str(e),
            },
        )
        return f"Error: {str(e)}"
    except Exception as e:
        logger.exception(
            "Error executing git diff",
            extra={
                "session_id": deps.session_id,
                "tool_name": "git_diff",
                "cwd": cwd,
            },
        )
        return f"Error: Execution error: {str(e)}"
