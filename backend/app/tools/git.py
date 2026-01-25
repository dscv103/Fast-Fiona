"""
Git tools for repository status and diff operations.

This module provides safe git command execution with workspace validation
and structured result handling.
"""

from __future__ import annotations

import logging

import anyio
import attr

from backend.app.deps import CodingDependencies

logger = logging.getLogger(__name__)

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
    Parse git status --porcelain output.

    Format:
    XY PATH
    Where X = index status, Y = working tree status

    Args:
        output: Output from git status --porcelain

    Returns:
        Tuple of (staged, changed, untracked) file lists
    """
    staged = []
    changed = []
    untracked = []

    for line in output.splitlines():
        if not line or not line.strip():
            continue

        # Porcelain format: "XY filename"
        if len(line) < 3:
            continue

        index_status = line[0]
        worktree_status = line[1]
        filepath = line[3:]  # Skip status chars and space

        # Untracked files
        if line.startswith("??"):
            untracked.append(filepath)
        # Staged changes (index has changes)
        elif index_status != " " and index_status != "?":
            staged.append(filepath)
        # Working tree changes (unstaged)
        elif worktree_status != " " and worktree_status != "?":
            changed.append(filepath)

    return staged, changed, untracked


async def git_status(
    deps: CodingDependencies,
    cwd: str = ".",
) -> GitStatus:
    """
    Get git repository status.

    Executes `git status --porcelain` to get machine-readable status and
    returns structured information about changed, staged, and untracked files.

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
            logger.error(f"Working directory is not a directory: {cwd}")
            return GitStatus(
                is_repository=False,
                error=f"Working directory is not a directory: {cwd}",
            )
    except ValueError as e:
        logger.error(f"Invalid working directory: {e}")
        return GitStatus(
            is_repository=False,
            error=str(e),
        )

    logger.info(f"Getting git status in {cwd}")

    try:
        process = await anyio.run_process(
            ["git", "status", "--porcelain"],
            cwd=safe_cwd,
            check=False,
        )

        if process.returncode != 0:
            stderr = process.stderr.decode("utf-8", errors="replace")
            logger.warning(f"Git status failed: {stderr}")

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
            f"Git status: {len(staged)} staged, {len(changed)} changed, {len(untracked)} untracked"
        )

        return GitStatus(
            is_repository=True,
            staged=staged,
            changed=changed,
            untracked=untracked,
        )

    except Exception as e:
        logger.exception("Error executing git status")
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
        logger.error(error_msg)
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

    logger.info(f"Getting git diff in {cwd}: {' '.join(cmd)}")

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
                    logger.warning(f"Not a git repository: {cwd}")
                    return "Error: Not a git repository"
                logger.error(f"Git diff --cached failed: {stderr}")
                return f"Error: {stderr}"

            if unstaged_process.returncode != 0:
                stderr = unstaged_process.stderr.decode("utf-8", errors="replace")
                logger.error(f"Git diff failed: {stderr}")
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
                logger.warning(f"Not a git repository: {cwd}")
                return "Error: Not a git repository"
            logger.error(f"Git diff failed: {stderr}")
            return f"Error: {stderr}"

        stdout = process.stdout.decode("utf-8", errors="replace")

        if not stdout.strip():
            return "No changes to show"

        logger.info(f"Git diff returned {len(stdout)} bytes")
        return stdout

    except ValueError as e:
        logger.error(f"Path validation error: {e}")
        return f"Error: {str(e)}"
    except Exception as e:
        logger.exception("Error executing git diff")
        return f"Error: Execution error: {str(e)}"
