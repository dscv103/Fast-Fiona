"""
Tool executor for coding agent.

This module provides a tool execution orchestrator that handles all coding
operations (filesystem, git, shell) with HITL approval flow integration.

Future integration with pydantic-ai:
    When pydantic-ai is added as a dependency, the ToolExecutor methods can be
    wrapped as pydantic-ai tool decorators:

    @coder_agent.tool
    async def read_file(ctx: RunContext[CodingDependencies], file_path: str) -> str:
        executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
        return await executor.read_file(file_path)

Logging Guidelines:
    All log messages use structured logging with the `extra` dict for machine-readable
    fields. This enables log correlation and searchability across tool executions.

    Standard fields:
    - session_id: ALWAYS include when available (enables session correlation)
    - tool_name: Name of tool being executed (read_file, git_status, etc.)
    - filepath: For file operations
    - command: For shell operations (sanitize secrets!)
    - cwd: For git/shell operations with working directory
    - operation: For high-level operations (create_session, store_plan, etc.)
    - reason: For warnings/errors (why was something blocked/failed)

    Log levels:
    - DEBUG: Detailed execution flow, cache hits/misses
    - INFO: User-initiated actions, tool executions, significant state changes
    - WARNING: Recoverable errors, validation failures, blocked commands
    - ERROR: Unrecoverable errors, exceptions

    Example:
        logger.info(
            "Reading file",
            extra={
                "session_id": self.session_id,
                "tool_name": "read_file",
                "filepath": file_path,
            },
        )
"""

from __future__ import annotations

import logging

import attr

from backend.app.deps import CodingDependencies
from backend.app.schemas import Failure, JsonDict, JsonList, Result, Success
from backend.app.tools import fs, git, shell
from backend.app.tools.shell import ShellResult, _sanitize_command_for_logging

logger = logging.getLogger(__name__)

# System prompt for LLM integration (future use with pydantic-ai)
SYSTEM_PROMPT = """You are an expert software engineer assistant.

You have access to filesystem, git, and shell tools to help with coding tasks.
Always explain your reasoning before making changes.
When modifying files, provide clear descriptions of what and why.
Follow best practices and maintain code quality.

Available tools:
- read_file: Read file contents from the workspace
- write_file: Write content to a file in the workspace
- list_files: List files in a directory
- apply_patch: Apply a unified diff patch to a file
- search_files: Search for pattern in files recursively
- execute_shell: Run shell commands (with restrictions)
- git_status: Get git repository status
- git_diff: Get git diff output

Security constraints:
- All file operations are sandboxed to the workspace root
- Shell commands are restricted to an allow-list
- Destructive commands require approval
- Network access is controlled
- Path traversal attacks are prevented

Always work safely and respect the sandbox boundaries.
"""


@attr.define
class ApprovalRequired(Exception):
    """
    Exception raised when a tool operation requires human approval.

    This exception captures the details of the pending operation for HITL flow.

    Attributes:
        tool_name: Name of the tool requiring approval
        arguments: Arguments passed to the tool
        reason: Human-readable explanation of why approval is required
    """

    tool_name: str
    arguments: JsonDict
    reason: str

    def __str__(self) -> str:
        """Format approval request message."""
        return (
            f"Approval required for {self.tool_name}: {self.reason}\n"
            f"Arguments: {self.arguments}"
        )


@attr.define
class ToolExecutor:
    """
    Orchestrates tool execution with HITL approval flow.

    This class provides async methods for all available coding tools,
    handling approval flow and consistent result formatting.

    Attributes:
        deps: Workspace dependencies and configuration
        session_id: Current session identifier

    Example:
        executor = ToolExecutor(
            deps=CodingDependencies(workspace_root=Path("/workspace")),
            session_id="session-123"
        )

        # Read a file
        content = await executor.read_file("src/main.py")

        # Write with approval handling
        try:
            result = await executor.write_file(
                file_path="src/main.py",
                content=new_content,
                reason="Fix bug in login function"
            )
        except ApprovalRequired as e:
            # Present approval request to human
            logger.info(f"Approval needed: {e}")
    """

    deps: CodingDependencies
    session_id: str

    # Filesystem operations

    async def read_file(self, file_path: str) -> str:
        """
        Read file contents from the workspace.

        Args:
            file_path: Path relative to workspace root

        Returns:
            File contents as string

        Raises:
            ValueError: If path is outside workspace
            FileNotFoundError: If file does not exist
            OSError: If file is too large or cannot be read

        Example with pydantic-ai:
            @coder_agent.tool
            async def read_file(ctx: RunContext[CodingDependencies], file_path: str) -> str:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.read_file(file_path)
        """
        logger.info(
            "Reading file",
            extra={
                "session_id": self.session_id,
                "tool_name": "read_file",
                "filepath": file_path,
            },
        )
        return await fs.read_file(self.deps, file_path)

    async def write_file(self, file_path: str, content: str, reason: str) -> str:
        """
        Write content to a file in the workspace.

        Args:
            file_path: Path relative to workspace root
            content: Content to write
            reason: Explanation for this change

        Returns:
            Success message

        Raises:
            ValueError: If path is outside workspace
            OSError: If file cannot be written

        Example with pydantic-ai:
            @coder_agent.tool
            async def write_file(
                ctx: RunContext[CodingDependencies],
                file_path: str,
                content: str,
                reason: str
            ) -> str:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.write_file(file_path, content, reason)
        """
        logger.info(
            "Writing file",
            extra={
                "session_id": self.session_id,
                "tool_name": "write_file",
                "filepath": file_path,
                "reason": reason,
            },
        )
        return await fs.write_file(self.deps, file_path, content, reason)

    async def list_files(self, directory: str = ".") -> list[str]:
        """
        List files in a directory.

        Args:
            directory: Directory path relative to workspace root (default: ".")

        Returns:
            List of relative file paths sorted alphabetically

        Raises:
            ValueError: If path is outside workspace
            NotADirectoryError: If path is not a directory

        Example with pydantic-ai:
            @coder_agent.tool
            async def list_files(
                ctx: RunContext[CodingDependencies],
                directory: str = "."
            ) -> list[str]:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.list_files(directory)
        """
        logger.info(
            "Listing files",
            extra={
                "session_id": self.session_id,
                "tool_name": "list_files",
                "directory": directory,
            },
        )
        return await fs.list_files(self.deps, directory)

    async def apply_patch(self, file_path: str, patch: str, reason: str) -> str:
        """
        Apply a unified diff patch to a file.

        Args:
            file_path: Path to file relative to workspace root
            patch: Unified diff patch content
            reason: Explanation for the patch operation

        Returns:
            Success message

        Raises:
            ValueError: If path is outside workspace or patch is invalid
            FileNotFoundError: If file does not exist
            OSError: If file cannot be patched

        Example with pydantic-ai:
            @coder_agent.tool
            async def apply_patch(
                ctx: RunContext[CodingDependencies],
                file_path: str,
                patch: str,
                reason: str
            ) -> str:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.apply_patch(file_path, patch, reason)
        """
        logger.info(
            "Applying patch",
            extra={
                "session_id": self.session_id,
                "tool_name": "apply_patch",
                "filepath": file_path,
                "reason": reason,
            },
        )
        return await fs.apply_patch(self.deps, file_path, patch, reason)

    async def search_files(
        self,
        pattern: str,
        directory: str = ".",
        file_glob: str = "**/*",
        max_matches: int = 100,
    ) -> JsonList:
        """
        Search for pattern in files recursively.

        Args:
            pattern: Regular expression pattern to search for
            directory: Directory to search relative to workspace_root (default: ".")
            file_glob: Glob pattern for files to search (default: "**/*")
            max_matches: Maximum number of matches to return (default: 100)

        Returns:
            List of match dictionaries with file_path, line_number, and line_content

        Raises:
            ValueError: If path is outside workspace or pattern is invalid
            NotADirectoryError: If path is not a directory

        Example with pydantic-ai:
            @coder_agent.tool
            async def search_files(
                ctx: RunContext[CodingDependencies],
                pattern: str,
                directory: str = ".",
                file_glob: str = "**/*",
                max_matches: int = 100,
            ) -> JsonList:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.search_files(pattern, directory, file_glob, max_matches)
        """
        logger.info(
            "Searching files",
            extra={
                "session_id": self.session_id,
                "tool_name": "search_files",
                "directory": directory,
                "pattern": pattern,
                "file_glob": file_glob,
                "max_matches": max_matches,
            },
        )
        return await fs.search_files(self.deps, pattern, directory, file_glob, max_matches)

    # Shell operations

    def _format_shell_output(self, result: ShellResult) -> str:
        """
        Format shell command output into a readable string.

        Args:
            result: ShellResult containing stdout, stderr, and exit code

        Returns:
            Formatted string with labeled sections for stdout, stderr, and exit code
        """
        output_lines = []
        if result.stdout:
            output_lines.append("STDOUT:")
            output_lines.append(result.stdout)
        if result.stderr:
            output_lines.append("STDERR:")
            output_lines.append(result.stderr)
        output_lines.append(f"EXIT CODE: {result.exit_code}")
        return "\n".join(output_lines)

    async def execute_shell(
        self,
        command: str,
        timeout_sec: int = 900,
        cwd: str = ".",
        allow_network: bool = False,
    ) -> Result[str, str]:
        """
        Execute a shell command in the workspace.

        Args:
            command: Shell command to execute
            timeout_sec: Timeout in seconds (default: 900)
            cwd: Working directory relative to workspace root (default: ".")
            allow_network: Whether to allow network access (default: False)

        Returns:
            Result[str, str]: Success with formatted output or Failure with error message.
            - Success: Contains formatted stdout, stderr, and exit code
            - Failure: Contains timeout message with stderr

        Raises:
            ValueError: If command is not allowed or path is outside workspace
            ApprovalRequired: If command requires human approval
            PermissionError: If command requires approval (converted to ApprovalRequired)

        Example with pydantic-ai:
            @coder_agent.tool
            async def execute_shell(
                ctx: RunContext[CodingDependencies],
                command: str,
                timeout_sec: int = 900,
                cwd: str = ".",
            ) -> Result[str, str]:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.execute_shell(command, timeout_sec, cwd)

        Example pattern matching:
            result = await executor.execute_shell("ls -la")
            match result:
                case Success(value=output):
                    print(f"Output: {output}")
                case Failure(error=err):
                    print(f"Failed: {err}")
        """
        logger.info(
            "Executing shell command",
            extra={
                "session_id": self.session_id,
                "tool_name": "execute_shell",
                "command": _sanitize_command_for_logging(command),
                "cwd": cwd,
                "timeout_sec": timeout_sec,
                "allow_network": allow_network,
            },
        )

        try:
            result = await shell.execute_shell(self.deps, command, timeout_sec, cwd, allow_network)

            # Return Failure for timeout
            if result.timed_out:
                return Failure(error=f"TIMEOUT: {result.stderr}")

            # Format and return Success
            output = self._format_shell_output(result)
            return Success(value=output)

        except PermissionError as e:
            # Convert PermissionError to ApprovalRequired for HITL flow
            raise ApprovalRequired(
                tool_name="execute_shell",
                arguments={
                    "command": command,
                    "timeout_sec": timeout_sec,
                    "cwd": cwd,
                    "allow_network": allow_network,
                },
                reason=str(e),
            ) from e

    # Git operations

    async def git_status(self, cwd: str = ".") -> JsonDict:
        """
        Get git repository status.

        Args:
            cwd: Working directory relative to workspace root (default: ".")

        Returns:
            Dictionary with repository status including:
            - is_repository: Whether directory is a git repository
            - changed: List of changed files (unstaged)
            - staged: List of staged files
            - untracked: List of untracked files
            - error: Error message if operation failed

        Example with pydantic-ai:
            @coder_agent.tool
            async def git_status(
                ctx: RunContext[CodingDependencies],
                cwd: str = "."
            ) -> JsonDict:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.git_status(cwd)
        """
        logger.info(
            "Getting git status",
            extra={
                "session_id": self.session_id,
                "tool_name": "git_status",
                "cwd": cwd,
            },
        )
        status = await git.git_status(self.deps, cwd)

        # Convert attrs object to dict for serialization
        return {
            "is_repository": status.is_repository,
            "changed": status.changed,
            "staged": status.staged,
            "untracked": status.untracked,
            "error": status.error,
        }

    async def git_diff(
        self,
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
            cwd: Working directory relative to workspace root (default: ".")
            ref1: First ref to compare (e.g., "HEAD", "main", commit hash)
            ref2: Second ref to compare (optional, defaults to working tree)
            file_path: Specific file to diff (optional)

        Returns:
            Diff output as string, or error message

        Raises:
            ValueError: If working directory is outside workspace

        Example with pydantic-ai:
            @coder_agent.tool
            async def git_diff(
                ctx: RunContext[CodingDependencies],
                cwd: str = ".",
                ref1: str | None = None,
                ref2: str | None = None,
                file_path: str | None = None,
            ) -> str:
                executor = ToolExecutor(deps=ctx.deps, session_id=ctx.deps.session_id)
                return await executor.git_diff(cwd, ref1, ref2, file_path)
        """
        logger.info(
            "Getting git diff",
            extra={
                "session_id": self.session_id,
                "tool_name": "git_diff",
                "cwd": cwd,
                "ref1": ref1,
                "ref2": ref2,
                "filepath": file_path,
            },
        )
        return await git.git_diff(self.deps, cwd, ref1, ref2, file_path)
