"""
Dependency injection for workspace configuration.

This module provides the core dependency configuration for the coding workspace,
including path validation and security enforcement.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import attr

if TYPE_CHECKING:
    from backend.app.config import AppConfig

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
        config: Application configuration (default: AppConfig with default values)
        allowed_commands: List of allowed shell commands
        denied_patterns: List of denied command patterns
        max_file_size_bytes: Maximum file size to read (default: from config)
        session_id: Current session ID
    """

    workspace_root: Path = attr.field(validator=_validate_workspace_root)
    config: AppConfig = attr.field()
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
    session_id: str = attr.field(default="default")

    @config.default
    def _default_config(self) -> AppConfig:
        """Create default AppConfig."""
        from backend.app.config import AppConfig

        return AppConfig()

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum file size in bytes (delegated to config)."""
        return self.config.max_file_size_bytes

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
