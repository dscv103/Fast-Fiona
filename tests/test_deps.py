"""Tests for CodingDependencies."""

from __future__ import annotations

from pathlib import Path

import pytest
from faker import Faker

from backend.app.deps import CodingDependencies

fake = Faker()


def test_create_valid_dependencies(tmp_workspace: Path) -> None:
    """Test creating valid CodingDependencies."""
    deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
    )

    assert deps.workspace_root == tmp_workspace
    assert deps.workspace_root.is_absolute()
    assert deps.workspace_root.exists()
    assert deps.session_id
    assert len(deps.allowed_commands) > 0
    assert len(deps.denied_patterns) > 0
    assert deps.max_file_size_bytes == 10 * 1024 * 1024


def test_workspace_root_must_be_absolute(tmp_workspace: Path) -> None:
    """Test that workspace_root must be absolute."""
    with pytest.raises(ValueError, match="must be absolute"):
        CodingDependencies(
            workspace_root=Path("relative/path"),
            session_id=fake.uuid4(),
        )


def test_workspace_root_must_exist(tmp_path: Path) -> None:
    """Test that workspace_root must exist."""
    non_existent = tmp_path / fake.uuid4()

    with pytest.raises(ValueError, match="does not exist"):
        CodingDependencies(
            workspace_root=non_existent,
            session_id=fake.uuid4(),
        )


def test_workspace_root_must_be_directory(tmp_path: Path) -> None:
    """Test that workspace_root must be a directory."""
    file_path = tmp_path / fake.file_name()
    file_path.write_text("test")

    with pytest.raises(ValueError, match="must be a directory"):
        CodingDependencies(
            workspace_root=file_path,
            session_id=fake.uuid4(),
        )


def test_resolve_safe_path_within_workspace(coding_deps: CodingDependencies) -> None:
    """Test resolving paths within workspace."""
    # Resolve a file that exists
    resolved = coding_deps.resolve_safe_path("README.md")
    assert resolved.is_absolute()
    assert resolved.exists()
    assert resolved.is_relative_to(coding_deps.workspace_root)

    # Resolve a nested path
    resolved = coding_deps.resolve_safe_path("src/main.py")
    assert resolved.is_absolute()
    assert resolved.exists()
    assert resolved.is_relative_to(coding_deps.workspace_root)


def test_resolve_safe_path_rejects_parent_traversal(
    coding_deps: CodingDependencies,
) -> None:
    """Test that path traversal with ../ is rejected."""
    with pytest.raises(ValueError, match="resolves outside workspace"):
        coding_deps.resolve_safe_path("../outside.txt")

    with pytest.raises(ValueError, match="resolves outside workspace"):
        coding_deps.resolve_safe_path("src/../../outside.txt")


def test_resolve_safe_path_rejects_absolute_outside(
    coding_deps: CodingDependencies,
    tmp_path: Path,
) -> None:
    """Test that absolute paths outside workspace are rejected."""
    outside_path = tmp_path.parent / fake.uuid4() / "file.txt"

    with pytest.raises(ValueError, match="resolves outside workspace"):
        coding_deps.resolve_safe_path(str(outside_path))


def test_resolve_safe_path_prevents_symlink_escape(
    coding_deps: CodingDependencies,
    tmp_path: Path,
) -> None:
    """Test that symlink escape is prevented."""
    # Create a directory outside workspace
    outside_dir = tmp_path.parent / fake.uuid4()
    outside_dir.mkdir()
    outside_file = outside_dir / "secret.txt"
    outside_file.write_text("secret data")

    try:
        # Create a symlink inside workspace pointing outside
        symlink_path = coding_deps.workspace_root / "escape_link"
        symlink_path.symlink_to(outside_dir)

        # Try to access file through symlink
        with pytest.raises(ValueError, match="resolves outside workspace"):
            coding_deps.resolve_safe_path("escape_link/secret.txt")

    finally:
        # Cleanup
        if outside_dir.exists():
            outside_file.unlink(missing_ok=True)
            outside_dir.rmdir()


def test_custom_allowed_commands(tmp_workspace: Path) -> None:
    """Test customizing allowed commands."""
    custom_commands = ["ls", "cat", "grep"]
    deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        allowed_commands=custom_commands,
    )

    assert deps.allowed_commands == custom_commands


def test_custom_denied_patterns(tmp_workspace: Path) -> None:
    """Test customizing denied patterns."""
    custom_patterns = ["rm", "delete", "drop"]
    deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        denied_patterns=custom_patterns,
    )

    assert deps.denied_patterns == custom_patterns


def test_custom_max_file_size(tmp_workspace: Path) -> None:
    """Test customizing max file size via config."""
    from backend.app.config import AppConfig

    max_size = 5 * 1024 * 1024  # 5MB
    custom_config = AppConfig(max_file_size_bytes=max_size)
    deps = CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
        config=custom_config,
    )

    assert deps.max_file_size_bytes == max_size
    assert deps.config.max_file_size_bytes == max_size
