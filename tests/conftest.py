"""
Pytest fixtures for Fast-Fiona backend tests.

This module provides common test fixtures including temporary workspaces
and dependency configuration.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from faker import Faker

from backend.app.deps import CodingDependencies

fake = Faker()


@pytest.fixture
def tmp_workspace(tmp_path: Path) -> Path:
    """
    Create a temporary directory with some test files.

    Args:
        tmp_path: Pytest's tmp_path fixture

    Returns:
        Path to temporary workspace
    """
    # Create some test files and directories
    (tmp_path / "README.md").write_text(f"# Test Project\n\nCreated by {fake.name()}\n")

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "__init__.py").write_text("")
    (tmp_path / "src" / "main.py").write_text('def main():\n    print("Hello, World!")\n')

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "__init__.py").write_text("")
    (tmp_path / "tests" / "test_main.py").write_text("def test_main():\n    assert True\n")

    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "sample.txt").write_text(f"Sample data: {fake.text()}\n")

    return tmp_path


@pytest.fixture
def coding_deps(tmp_workspace: Path) -> CodingDependencies:
    """
    Create CodingDependencies with the tmp_workspace.

    Args:
        tmp_workspace: Temporary workspace fixture

    Returns:
        CodingDependencies configured for testing
    """
    return CodingDependencies(
        workspace_root=tmp_workspace,
        session_id=fake.uuid4(),
    )
