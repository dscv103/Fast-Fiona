"""Tests demonstrating attrs-based fixture usage and benefits."""

from __future__ import annotations

from typing import Callable

import attr
import pytest

from tests.conftest import SampleData, SamplePlan, SampleUser


def test_sample_user_type_safe_access(sample_user: SampleUser) -> None:
    """Test that sample_user fixture provides type-safe access."""
    # Type-safe attribute access (no dict keys!)
    user_id = sample_user.user_id
    assert user_id is not None
    assert isinstance(user_id, str)

    # IDE autocomplete works on attrs classes
    assert "@" in sample_user.email
    assert sample_user.username is not None


def test_sample_data_nested_attrs(sample_data: SampleData) -> None:
    """Test nested attrs access in sample_data fixture."""
    # Nested attrs access is type-safe
    assert isinstance(sample_data.metadata.score, int)
    assert 1 <= sample_data.metadata.score <= 100
    assert isinstance(sample_data.metadata.active, bool)

    # All fields accessible with type safety
    assert sample_data.id is not None
    assert sample_data.name is not None
    assert "@" in sample_data.email


def test_sample_plan_with_defaults(sample_plan: SamplePlan) -> None:
    """Test that sample_plan has correct defaults."""
    assert sample_plan.plan_id is not None
    assert sample_plan.session_id is not None
    assert sample_plan.title == "Test Plan"
    assert sample_plan.steps == []
    assert sample_plan.status == "pending"


def test_attrs_to_dict_conversion(sample_user: SampleUser) -> None:
    """Test converting attrs instance to dict when needed."""
    # Convert to dict for API calls or serialization
    user_dict = attr.asdict(sample_user)

    assert isinstance(user_dict, dict)
    assert user_dict["user_id"] == sample_user.user_id
    assert user_dict["username"] == sample_user.username
    assert user_dict["email"] == sample_user.email


def test_attrs_equality(user_factory: Callable[..., SampleUser]) -> None:
    """Test attrs provides automatic equality checking."""
    user1 = user_factory(user_id="123", username="alice", email="alice@example.com")
    user2 = user_factory(user_id="123", username="alice", email="alice@example.com")
    user3 = user_factory(user_id="456", username="bob", email="bob@example.com")

    # Same values = equal
    assert user1 == user2

    # Different values = not equal
    assert user1 != user3


def test_attrs_repr(sample_user: SampleUser) -> None:
    """Test attrs provides automatic string representation."""
    repr_str = repr(sample_user)

    assert "SampleUser" in repr_str
    assert sample_user.user_id in repr_str
    assert sample_user.email in repr_str


def test_user_factory_creates_unique_users(user_factory: Callable[..., SampleUser]) -> None:
    """Test user factory creates multiple unique users."""
    user1 = user_factory()
    user2 = user_factory()

    # Each call creates a new user with unique ID
    assert user1.user_id != user2.user_id
    assert user1.username != user2.username


def test_user_factory_with_overrides(user_factory: Callable[..., SampleUser]) -> None:
    """Test user factory allows overriding specific fields."""
    custom_email = "custom@example.com"
    user = user_factory(email=custom_email)

    # Override works
    assert user.email == custom_email

    # Other fields still generated
    assert user.user_id is not None
    assert user.username is not None


def test_plan_factory_creates_multiple_plans(plan_factory: Callable[..., SamplePlan]) -> None:
    """Test plan factory creates multiple unique plans."""
    plan1 = plan_factory()
    plan2 = plan_factory(title="Custom Plan", status="in_progress")

    assert plan1.plan_id != plan2.plan_id
    assert plan1.title != plan2.title
    assert plan1.status == "pending"
    assert plan2.status == "in_progress"


def test_data_factory_with_nested_override(data_factory: Callable[..., SampleData]) -> None:
    """Test data factory with nested metadata override."""
    data = data_factory(
        name="Alice",
        metadata={"score": 95, "active": True},
    )

    assert data.name == "Alice"
    assert data.metadata.score == 95
    assert data.metadata.active is True


def test_attrs_immutability_can_be_modified() -> None:
    """Test that our test attrs classes are mutable (not frozen)."""
    from tests.conftest import SampleUser

    user = SampleUser(
        user_id="123",
        username="alice",
        email="alice@example.com",
    )

    # Can modify fields (not frozen)
    user.username = "alice_updated"
    assert user.username == "alice_updated"


def test_attrs_field_validation() -> None:
    """Test that attrs classes have type hints."""
    from tests.conftest import SampleUser

    # Type hints are preserved
    assert hasattr(SampleUser, "__annotations__")
    assert "user_id" in SampleUser.__annotations__
    assert "username" in SampleUser.__annotations__
    assert "email" in SampleUser.__annotations__


# Demonstration of improved error catching
# -----------------------------------------------------------------------------


def test_typo_prevention_demo(sample_user: SampleUser) -> None:
    """
    Demonstrate that typos are caught with attrs.

    With dict-based fixtures:
        user["usr_id"]  # KeyError at runtime!

    With attrs-based fixtures:
        user.usr_id  # AttributeError caught by type checker!
    """
    # Correct attribute access works
    assert sample_user.user_id is not None

    # Typo would be caught by mypy before runtime:
    # sample_user.usr_id  # mypy error: "SampleUser" has no attribute "usr_id"


def test_autocomplete_demo(sample_data: SampleData) -> None:
    """
    Demonstrate IDE autocomplete benefits.

    With dict-based fixtures:
        data["   # No IDE suggestions

    With attrs-based fixtures:
        data.   # IDE shows: id, name, email, created_at, metadata
    """
    # All fields are autocompleted by IDE
    assert sample_data.id is not None
    assert sample_data.name is not None
    assert sample_data.email is not None
    assert sample_data.created_at is not None
    assert sample_data.metadata is not None


# Integration with existing patterns
# -----------------------------------------------------------------------------


def test_attrs_works_with_existing_patterns(sample_plan: SamplePlan) -> None:
    """Test that attrs fixtures work with existing test patterns."""
    # Can still convert to dict for compatibility
    plan_dict = attr.asdict(sample_plan)

    assert plan_dict["plan_id"] == sample_plan.plan_id
    assert plan_dict["session_id"] == sample_plan.session_id
    assert plan_dict["title"] == sample_plan.title

    # Dict can be used with existing APIs
    assert isinstance(plan_dict, dict)
    assert "steps" in plan_dict
