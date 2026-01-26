"""
Shell tool with approval and sandbox checks.

This module provides safe shell command execution with allow-list/deny-list
enforcement and timeout handling.

Security considerations:
- Commands are validated against allow-list and deny-list
- Shell metacharacters are blocked to prevent command chaining and injection
- Command substitution ($(), ``) is blocked
- Redirects (<, >) are blocked to prevent file overwrite attacks
- Wildcards (*, ?, []) are blocked to prevent unintended expansion
- Destructive commands require human approval
- Environment is restricted to essential variables only
"""

from __future__ import annotations

import logging
import os
import re
import shlex

import anyio
import attr

from backend.app.deps import CodingDependencies

logger = logging.getLogger(__name__)

# Shell metacharacters that enable command injection, chaining, or unintended expansion.
# This regex blocks all characters that could be exploited for:
#   ;     - command separator (allows executing multiple commands)
#   &     - background execution / AND operator (cmd1 && cmd2)
#   |     - pipe operator / OR operator (cmd1 || cmd2)
#   `     - command substitution (legacy backtick syntax)
#   $     - variable expansion / command substitution ($VAR, $(cmd))
#   <     - input redirection (could read sensitive files)
#   >     - output redirection (could overwrite files)
#   {     - brace expansion (echo {a,b,c} -> a b c)
#   }     - brace expansion closing
#   (     - subshell execution / command grouping
#   )     - subshell execution closing
#   [     - character class / test command
#   ]     - character class closing
#   *     - wildcard (matches any characters, e.g., rm * is dangerous)
#   ?     - wildcard (matches single character)
#   ~     - home directory expansion (~/ -> /home/user/)
#   #     - comment character (can hide commands after it)
#   !     - history expansion / negation in bash
#   \n    - newline (allows injecting additional commands)
#   \r    - carriage return (allows injecting additional commands)
#
# Security: This is defense-in-depth alongside the allow-list.
# Even if a command starts with an allowed prefix, blocking metacharacters
# prevents injection of additional commands or arguments.
SHELL_METACHARACTERS = re.compile(r"[;&|`$<>{}()\[\]*?~#!\r\n]")

# Allowed environment variables for shell execution (safe subset)
SAFE_ENV_VARS = {"PATH", "HOME", "USER", "SHELL", "TERM", "LANG", "LC_ALL"}


@attr.define
class ShellResult:
    """Result of a shell command execution."""

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False


def _get_safe_env() -> dict[str, str]:
    """Get a restricted environment for shell execution."""
    return {k: v for k, v in os.environ.items() if k in SAFE_ENV_VARS}


# Patterns for sanitizing sensitive data in commands before logging
# These patterns redact common authentication tokens, API keys, and passwords
_REDACTED = r"\1***REDACTED***"
_SENSITIVE_PATTERNS = [
    # Bearer tokens (e.g., "Authorization: Bearer sk-xxx")
    # Uses [^\s'"]+ to match base64/URL-safe tokens with / and +
    (re.compile(r"(bearer\s+)[^\s'\"]+", re.IGNORECASE), _REDACTED),
    # Token headers (e.g., "-H 'X-Token: xxx'")
    (re.compile(r"(['\"]?[\w-]*token['\"]?\s*[:=]\s*['\"]?)[^\s'\"]+", re.IGNORECASE), _REDACTED),
    # API key parameters (e.g., "api_key=xxx")
    (re.compile(r"(['\"]?api[_-]?key['\"]?\s*[:=]\s*['\"]?)[^\s'\"]+", re.IGNORECASE), _REDACTED),
    # Password parameters (e.g., "password=xxx")
    (re.compile(r"(['\"]?password['\"]?\s*[:=]\s*['\"]?)[^\s'\"]+", re.IGNORECASE), _REDACTED),
    # Secret parameters (e.g., "secret=xxx")
    (re.compile(r"(['\"]?secret['\"]?\s*[:=]\s*['\"]?)[^\s'\"]+", re.IGNORECASE), _REDACTED),
    # AWS access keys (AKIA for permanent, ASIA for temporary credentials)
    (re.compile(r"\b(A[KS]IA[0-9A-Z]{16})\b"), "***REDACTED_AWS_KEY***"),
    # AWS secret access keys (40 character base64-like strings following specific patterns)
    (re.compile(
        r"(aws[_-]?secret[_-]?(?:access[_-]?)?key['\"\s]*[:=]['\"\s]*)[A-Za-z0-9/+=]{40}",
        re.IGNORECASE,
    ), _REDACTED),
]


def sanitize_command_for_logging(command: str) -> str:
    """
    Sanitize a command by redacting sensitive information before logging.

    This function redacts common patterns for:
    - Bearer tokens (including base64/JWT tokens)
    - API keys
    - Passwords
    - Secrets
    - AWS access keys (AKIA permanent, ASIA temporary credentials)
    - AWS secret access keys

    Args:
        command: The command string to sanitize

    Returns:
        Sanitized command with sensitive values replaced by ***REDACTED***
    """
    sanitized = command
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def _contains_shell_metacharacters(command: str) -> bool:
    """
    Check if command contains shell metacharacters.

    Blocks all characters that could enable command injection,
    command chaining, or unintended expansion.

    Security: This is defense-in-depth alongside the allow-list.
    Even if a command starts with an allowed prefix, metacharacters
    prevent injection of additional commands or arguments.

    Blocked characters: ; & | ` $ < > { } ( ) [ ] * ? ~ # ! \\n \\r

    Args:
        command: Shell command to check

    Returns:
        True if command contains metacharacters, False otherwise
    """
    return bool(SHELL_METACHARACTERS.search(command))


def is_command_allowed(deps: CodingDependencies, command: str) -> bool:
    """
    Check if command is allowed based on allow-list and deny-list.

    Security: This function blocks shell metacharacters to prevent command
    chaining attacks (e.g., "echo test && malicious_command").

    Args:
        deps: Workspace dependencies and configuration
        command: Shell command to check

    Returns:
        True if command is allowed, False otherwise
    """
    # Sanitize command for logging to prevent leaking secrets
    sanitized_command = sanitize_command_for_logging(command)

    # Block shell metacharacters to prevent command chaining/injection
    if _contains_shell_metacharacters(command):
        logger.warning(
            "Command blocked: contains shell metacharacters",
            extra={
                "session_id": deps.session_id,
                "tool_name": "execute_shell",
                "command": sanitized_command,
                "reason": "shell_metacharacters",
            },
        )
        return False

    # Check against denied patterns first
    for pattern in deps.denied_patterns:
        if pattern in command:
            logger.warning(
                "Command blocked: denied pattern",
                extra={
                    "session_id": deps.session_id,
                    "tool_name": "execute_shell",
                    "command": sanitized_command,
                    "reason": "denied_pattern",
                    "pattern": pattern,
                },
            )
            return False

    # Extract the first command (handle pipes, redirects, etc.)
    try:
        parts = shlex.split(command)
        if not parts:
            return False
        base_command = parts[0]
    except ValueError:
        # If command can't be parsed, deny it
        logger.warning(
            "Command blocked: cannot parse",
            extra={
                "session_id": deps.session_id,
                "tool_name": "execute_shell",
                "command": sanitized_command,
                "reason": "parse_error",
            },
        )
        return False

    # Check if base command is in allowed list
    for allowed in deps.allowed_commands:
        if base_command == allowed or base_command.endswith(f"/{allowed}"):
            return True

    logger.warning(
        "Command blocked: not in allow-list",
        extra={
            "session_id": deps.session_id,
            "tool_name": "execute_shell",
            "command": sanitized_command,
            "reason": "not_allowed",
            "base_command": base_command,
        },
    )
    return False


def requires_approval(deps: CodingDependencies, command: str) -> bool:
    """
    Check if command requires human approval.

    Security: All destructive commands require approval. For mv, BOTH source
    and destination paths are validated to be within the workspace.

    Args:
        deps: Workspace dependencies and configuration
        command: Shell command to check

    Returns:
        True if command requires approval, False otherwise
    """
    destructive_commands = ["rm", "chmod", "chown", "mv"]

    try:
        parts = shlex.split(command)
        if not parts:
            # Treat empty/whitespace-only commands as requiring approval,
            # consistent with the behavior for other unparseable commands.
            return True
        base_command = parts[0]

        # Check if it's a destructive command
        for cmd in destructive_commands:
            if base_command == cmd or base_command.endswith(f"/{cmd}"):
                # Special case: mv requires approval if any path is outside workspace
                if cmd == "mv" and len(parts) >= 3:
                    try:
                        # Validate ALL paths (both sources and destination)
                        # parts[1:-1] are sources, parts[-1] is destination
                        for path in parts[1:]:
                            # Skip flags (start with -)
                            if path.startswith("-"):
                                continue
                            deps.resolve_safe_path(path)
                        # If all paths validate, no approval needed
                        return False
                    except ValueError:
                        # Some path is outside workspace
                        return True
                return True

        return False

    except ValueError:
        # If command can't be parsed, require approval
        return True


async def execute_shell(
    deps: CodingDependencies,
    command: str,
    timeout_sec: int = 900,
    cwd: str = ".",
    allow_network: bool = False,
) -> ShellResult:
    """
    Execute shell command with sandbox enforcement.

    Security considerations:
    - Commands are validated against allow-list
    - Shell metacharacters are blocked
    - Environment is restricted to safe variables
    - Working directory is validated to be within workspace

    Args:
        deps: Workspace dependencies and configuration
        command: Shell command to execute
        timeout_sec: Timeout in seconds (default: 900)
        cwd: Working directory relative to workspace_root
        allow_network: Whether to allow network access (currently advisory)

    Returns:
        ShellResult with exit code, stdout, stderr, and timeout flag

    Raises:
        ValueError: If command is not allowed or path is outside workspace
        PermissionError: If command requires approval
    """
    # Validate command is allowed
    if not is_command_allowed(deps, command):
        raise ValueError(f"Command not allowed: {command}")

    # Check if approval is required
    if requires_approval(deps, command):
        raise PermissionError(f"Command requires human approval: {command}")

    # Validate working directory is within workspace
    safe_cwd = deps.resolve_safe_path(cwd)
    if not safe_cwd.is_dir():
        raise ValueError(f"Working directory is not a directory: {cwd}")

    # Sanitize command for logging to prevent leaking secrets
    sanitized_command = sanitize_command_for_logging(command)

    logger.info(
        "Executing shell command",
        extra={
            "session_id": deps.session_id,
            "tool_name": "execute_shell",
            "command": sanitized_command,
            "cwd": cwd,
            "timeout_sec": timeout_sec,
            "allow_network": allow_network,
        },
    )

    # Get restricted environment for security
    safe_env = _get_safe_env()

    timed_out = False
    try:
        # Execute via bash with --noprofile --norc to avoid loading startup files
        # This prevents unexpected side effects from user/system shell configuration
        with anyio.fail_after(timeout_sec):
            process = await anyio.run_process(
                ["/bin/bash", "--noprofile", "--norc", "-c", command],
                cwd=safe_cwd,
                env=safe_env,
                check=False,
            )

        exit_code = process.returncode
        stdout = process.stdout.decode("utf-8", errors="replace")
        stderr = process.stderr.decode("utf-8", errors="replace")

    except TimeoutError:
        logger.warning(
            "Command timed out",
            extra={
                "session_id": deps.session_id,
                "tool_name": "execute_shell",
                "command": sanitized_command,
                "timeout_sec": timeout_sec,
            },
        )
        timed_out = True
        exit_code = -1
        stdout = ""
        stderr = f"Command timed out after {timeout_sec} seconds"

    except Exception as e:
        logger.error(
            "Error executing command",
            extra={
                "session_id": deps.session_id,
                "tool_name": "execute_shell",
                "command": sanitized_command,
                "error": str(e),
            },
        )
        exit_code = -1
        stdout = ""
        stderr = f"Execution error: {str(e)}"

    logger.info(
        "Command completed",
        extra={
            "session_id": deps.session_id,
            "tool_name": "execute_shell",
            "command": sanitized_command,
            "exit_code": exit_code,
        },
    )

    return ShellResult(
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        timed_out=timed_out,
    )
