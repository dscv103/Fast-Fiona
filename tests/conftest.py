"""
Pytest fixtures for Fast-Fiona backend tests.

This module provides common test fixtures including temporary workspaces
and dependency configuration.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import attr
import pytest
from faker import Faker

from backend.app.deps import CodingDependencies

fake = Faker()


# Test data classes using attrs for type safety
# -----------------------------------------------------------------------------


@attr.define
class SampleMetadata:
    """Sample metadata structure for tests."""

    score: int
    active: bool


@attr.define
class SampleData:
    """Generic sample data for tests."""

    id: str
    name: str
    email: str
    created_at: str
    metadata: SampleMetadata


@attr.define
class SampleUser:
    """Sample user data for tests."""

    user_id: str
    username: str
    email: str


@attr.define
class SamplePlan:
    """Sample plan data for tests."""

    plan_id: str
    session_id: str
    title: str
    steps: list[dict[str, Any]] = attr.field(factory=list)
    status: str = "pending"


@attr.define
class SampleSession:
    """Sample session data for tests."""

    session_id: str
    workspace_root: str
    state: str = "active"
    pending_approvals: list[str] = attr.field(factory=list)
    completed_tool_calls: list[str] = attr.field(factory=list)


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


# Fixtures using attrs classes for type-safe test data
# -----------------------------------------------------------------------------


@pytest.fixture
def sample_data() -> SampleData:
    """Generate realistic test data with type safety."""
    return SampleData(
        id=fake.uuid4(),
        name=fake.name(),
        email=fake.email(),
        created_at=fake.iso8601(),
        metadata=SampleMetadata(
            score=fake.random_int(1, 100),
            active=fake.boolean(),
        ),
    )


@pytest.fixture
def sample_user() -> SampleUser:
    """Generate test user."""
    return SampleUser(
        user_id=fake.uuid4(),
        username=fake.user_name(),
        email=fake.email(),
    )


@pytest.fixture
def sample_plan() -> SamplePlan:
    """Generate test plan."""
    return SamplePlan(
        plan_id=fake.uuid4(),
        session_id=fake.uuid4(),
        title="Test Plan",
        steps=[],
    )


@pytest.fixture
def sample_session() -> SampleSession:
    """Generate test session."""
    return SampleSession(
        session_id=fake.uuid4(),
        workspace_root="/tmp/workspace",
    )


# Factory fixtures for creating multiple instances
# -----------------------------------------------------------------------------


@pytest.fixture
def user_factory() -> Callable[..., SampleUser]:
    """Factory for creating multiple test users."""

    def _make_user(**overrides: Any) -> SampleUser:
        defaults = {
            "user_id": fake.uuid4(),
            "username": fake.user_name(),
            "email": fake.email(),
        }
        defaults.update(overrides)
        return SampleUser(**defaults)

    return _make_user


@pytest.fixture
def plan_factory() -> Callable[..., SamplePlan]:
    """Factory for creating multiple test plans."""

    def _make_plan(**overrides: Any) -> SamplePlan:
        defaults = {
            "plan_id": fake.uuid4(),
            "session_id": fake.uuid4(),
            "title": fake.sentence(),
            "steps": [],
            "status": "pending",
        }
        defaults.update(overrides)
        return SamplePlan(**defaults)

    return _make_plan


@pytest.fixture
def data_factory() -> Callable[..., SampleData]:
    """Factory for creating multiple test data instances."""

    def _make_data(**overrides: Any) -> SampleData:
        # Handle metadata separately
        metadata_overrides = overrides.pop("metadata", {})
        metadata_defaults = {
            "score": fake.random_int(1, 100),
            "active": fake.boolean(),
        }
        metadata_defaults.update(metadata_overrides)

        defaults = {
            "id": fake.uuid4(),
            "name": fake.name(),
            "email": fake.email(),
            "created_at": fake.iso8601(),
            "metadata": SampleMetadata(**metadata_defaults),
        }
        defaults.update(overrides)
        return SampleData(**defaults)

    return _make_data
