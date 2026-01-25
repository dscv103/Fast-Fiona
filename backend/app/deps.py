"""
Dependency injection for workspace configuration.

This module provides the core dependency configuration for the coding workspace,
including path validation and security enforcement.
"""

from __future__ import annotations

import logging
from pathlib import Path

import attr

logger = logging.getLogger(__name__)


def _validate_workspace_root(
    instance: CodingDependencies, attribute: attr.Attribute, value: Path
) -> None:
    """Validate that workspace_root exists and is absolute."""
    if not value.is_absolute():
        raise ValueError(f"workspace_root must be absolute, got: {value}")
    if not value.exists():
        raise ValueError(f"workspace_root does not exist: {value}")
    if not value.is_dir():
        raise ValueError(f"workspace_root must be a directory: {value}")


@attr.define
class CodingDependencies:
    """
    Configuration and dependencies for the coding workspace.

    Attributes:
        workspace_root: The root directory for the coding workspace
        allowed_commands: List of allowed shell commands
        denied_patterns: List of denied command patterns
        max_file_size_bytes: Maximum file size to read (default: 10MB)
        session_id: Current session ID
    """

    workspace_root: Path = attr.field(validator=_validate_workspace_root)
    allowed_commands: list[str] = attr.field(
        factory=lambda: [
            "pytest",
            "ruff",
            "uv",
            "git",
            "rg",
            "ls",
            "cat",
            "head",
            "tail",
            "grep",
            "find",
            "echo",
            "pwd",
            "sleep",
            "exit",
            "rm",
            "chmod",
            "chown",
            "mv",
        ]
    )
    denied_patterns: list[str] = attr.field(
        factory=lambda: [
            "rm -rf",
            "sudo",
            "mkfs",
            "mount",
            "dd if=",
            "iptables",
            "curl | sh",
        ]
    )
    max_file_size_bytes: int = attr.field(default=10 * 1024 * 1024)  # 10MB
    session_id: str = attr.field(default="default")

    def resolve_safe_path(self, relative_path: str) -> Path:
        """
        Resolve a path relative to workspace_root with symlink escape protection.

        Args:
            relative_path: Path relative to workspace_root

        Returns:
            Resolved absolute path

        Raises:
            ValueError: If resolved path is outside workspace_root
        """
        # Resolve the path relative to workspace_root
        candidate = (self.workspace_root / relative_path).resolve()

        # Get the real path of workspace_root to handle symlinks
        real_workspace = self.workspace_root.resolve()

        # Check if the resolved path is within workspace_root
        try:
            candidate.relative_to(real_workspace)
        except ValueError as e:
            raise ValueError(
                f"Path '{relative_path}' resolves outside workspace: "
                f"{candidate} not in {real_workspace}"
            ) from e

        return candidate
