"""Tests for async session store."""

from __future__ import annotations

import asyncio

import attr
import pytest
from faker import Faker

from backend.app.planning import Plan, PlanStatus, plan_to_dict
from backend.app.session import SessionStore, get_session_store, reset_session_store

fake = Faker()


@pytest.fixture
async def session_store() -> SessionStore:
    """Create a fresh SessionStore for each test."""
    # Reset the global singleton and return it to avoid cross-test interference
    await reset_session_store()
    return await get_session_store()


@pytest.mark.anyio
async def test_get_or_create_new_session(session_store: SessionStore) -> None:
    """Test creating a new session."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    session = await session_store.get_or_create(session_id, workspace_root)

    assert session.session_id == session_id
    assert session.workspace_root == workspace_root
    assert session.state == "active"
    assert len(session.pending_approvals) == 0
    assert len(session.completed_tool_calls) == 0


@pytest.mark.anyio
async def test_get_or_create_existing_session(session_store: SessionStore) -> None:
    """Test retrieving an existing session."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    session1 = await session_store.get_or_create(session_id, workspace_root)
    original_created_at = session1.created_at

    # Get same session
    session2 = await session_store.get_or_create(session_id, workspace_root)

    assert session2.session_id == session_id
    assert session2.created_at == original_created_at
    assert session2.last_activity > original_created_at


@pytest.mark.anyio
async def test_get_session(session_store: SessionStore) -> None:
    """Test getting a session by ID."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Get session
    session = await session_store.get(session_id)

    assert session is not None
    assert session.session_id == session_id


@pytest.mark.anyio
async def test_get_nonexistent_session(session_store: SessionStore) -> None:
    """Test getting a session that doesn't exist."""
    session_id = fake.uuid4()

    session = await session_store.get(session_id)

    assert session is None


@pytest.mark.anyio
async def test_update_session(session_store: SessionStore) -> None:
    """Test updating session data."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    session = await session_store.get_or_create(session_id, workspace_root)
    session.state = "planning"

    # Update session
    await session_store.update(session)

    # Verify update
    updated_session = await session_store.get(session_id)
    assert updated_session is not None
    assert updated_session.state == "planning"


@pytest.mark.anyio
async def test_add_pending_approval(session_store: SessionStore) -> None:
    """Test adding a pending approval."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    tool_call_id = fake.uuid4()

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Add pending approval
    request = {
        "tool_name": "write_file",
        "arguments": {"file_path": "test.txt", "content": "test"},
    }
    await session_store.add_pending_approval(session_id, tool_call_id, request)

    # Verify
    session = await session_store.get(session_id)
    assert session is not None
    assert tool_call_id in session.pending_approvals
    assert session.pending_approvals[tool_call_id] == request
    assert session.state == "waiting_approval"


@pytest.mark.anyio
async def test_resolve_approval(session_store: SessionStore) -> None:
    """Test resolving a pending approval."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    tool_call_id = fake.uuid4()

    # Create session and add pending approval
    await session_store.get_or_create(session_id, workspace_root)
    request = {"tool_name": "write_file", "arguments": {}}
    await session_store.add_pending_approval(session_id, tool_call_id, request)

    # Resolve approval
    await session_store.resolve_approval(session_id, tool_call_id, {"success": True})

    # Verify
    session = await session_store.get(session_id)
    assert session is not None
    assert tool_call_id not in session.pending_approvals
    assert session.state == "active"


@pytest.mark.anyio
async def test_mark_tool_completed(session_store: SessionStore) -> None:
    """Test marking a tool call as completed."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    tool_call_id = fake.uuid4()

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Mark tool as completed
    await session_store.mark_tool_completed(session_id, tool_call_id)

    # Verify
    assert await session_store.is_tool_completed(session_id, tool_call_id)


@pytest.mark.anyio
async def test_is_tool_completed_nonexistent_session(session_store: SessionStore) -> None:
    """Test checking completion status for nonexistent session."""
    session_id = fake.uuid4()
    tool_call_id = fake.uuid4()

    result = await session_store.is_tool_completed(session_id, tool_call_id)

    assert result is False


@pytest.mark.anyio
async def test_clear_session(session_store: SessionStore) -> None:
    """Test clearing a session."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Clear session
    await session_store.clear_session(session_id)

    # Verify
    session = await session_store.get(session_id)
    assert session is None


@pytest.mark.anyio
async def test_list_sessions(session_store: SessionStore) -> None:
    """Test listing all sessions."""
    session_ids = [fake.uuid4() for _ in range(3)]
    workspace_root = "/tmp/workspace"

    # Create multiple sessions
    for session_id in session_ids:
        await session_store.get_or_create(session_id, workspace_root)

    # List sessions
    listed_ids = await session_store.list_sessions()

    assert len(listed_ids) == 3
    assert set(listed_ids) == set(session_ids)


@pytest.mark.anyio
async def test_get_session_count(session_store: SessionStore) -> None:
    """Test getting session count."""
    workspace_root = "/tmp/workspace"

    # Create sessions
    for _ in range(5):
        await session_store.get_or_create(fake.uuid4(), workspace_root)

    count = await session_store.get_session_count()

    assert count == 5


@pytest.mark.anyio
async def test_concurrent_session_creation() -> None:
    """Test concurrent session creation with different session IDs."""
    store = SessionStore()

    # Create 10 sessions concurrently
    session_ids = await asyncio.gather(
        *[store.get_or_create(fake.uuid4(), f"/tmp/workspace_{i}") for i in range(10)]
    )

    # All sessions should be created
    assert len(session_ids) == 10

    # All sessions should be unique
    unique_ids = set(s.session_id for s in session_ids)
    assert len(unique_ids) == 10

    # All sessions should be retrievable
    for session in session_ids:
        retrieved = await store.get(session.session_id)
        assert retrieved is not None
        assert retrieved.session_id == session.session_id


@pytest.mark.anyio
async def test_concurrent_get_or_create_same_session() -> None:
    """Test concurrent get_or_create for the same session ID validates race-safety."""
    store = SessionStore()
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Call get_or_create concurrently with the same session_id
    sessions = await asyncio.gather(
        *[store.get_or_create(session_id, workspace_root) for _ in range(10)]
    )

    # All should return the same session object
    assert len(sessions) == 10

    # All sessions should have the same session_id
    for session in sessions:
        assert session.session_id == session_id

    # All should have the same created_at (only one session was created)
    created_at_values = [s.created_at for s in sessions]
    assert (
        len(set(created_at_values)) == 1
    ), "All concurrent calls should get the same session instance"

    # Verify only one session exists in the store
    all_sessions = await store.list_sessions()
    assert len(all_sessions) == 1
    assert all_sessions[0] == session_id


@pytest.mark.anyio
async def test_concurrent_approval_operations() -> None:
    """Test concurrent approval operations."""
    store = SessionStore()
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    await store.get_or_create(session_id, workspace_root)

    # Add multiple pending approvals concurrently
    tool_call_ids = [fake.uuid4() for _ in range(10)]
    requests = [{"tool_name": f"tool_{i}", "arguments": {}} for i in range(10)]

    await asyncio.gather(
        *[store.add_pending_approval(session_id, tool_call_ids[i], requests[i]) for i in range(10)]
    )

    # Verify all approvals were added
    session = await store.get(session_id)
    assert session is not None
    assert len(session.pending_approvals) == 10

    # Resolve all approvals concurrently
    await asyncio.gather(
        *[
            store.resolve_approval(session_id, tool_call_id, {"success": True})
            for tool_call_id in tool_call_ids
        ]
    )

    # Verify all approvals were resolved
    session = await store.get(session_id)
    assert session is not None
    assert len(session.pending_approvals) == 0
    assert session.state == "active"


@pytest.mark.anyio
async def test_store_plan(session_store: SessionStore) -> None:
    """Test storing a plan."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_id = f"plan_{fake.uuid4()}"

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Create plan data
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title="Test Plan",
        description="A test plan",
        steps=[],
        status=PlanStatus.pending,
    )

    # Store plan
    await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))

    # Verify
    plan_data = await session_store.get_plan(session_id, plan_id)
    assert plan_data is not None
    assert plan_data["plan_id"] == plan_id
    assert plan_data["title"] == "Test Plan"


@pytest.mark.anyio
async def test_get_plan_nonexistent(session_store: SessionStore) -> None:
    """Test getting a plan that doesn't exist."""
    session_id = fake.uuid4()
    plan_id = f"plan_{fake.uuid4()}"

    plan_data = await session_store.get_plan(session_id, plan_id)

    assert plan_data is None


@pytest.mark.anyio
async def test_update_plan(session_store: SessionStore) -> None:
    """Test updating a plan."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_id = f"plan_{fake.uuid4()}"

    # Create session and plan
    await session_store.get_or_create(session_id, workspace_root)
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title="Original Title",
        description="Original description",
        steps=[],
        status=PlanStatus.pending,
    )
    await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))

    # Update plan
    plan.title = "Updated Title"
    result = await session_store.update_plan(session_id, plan_id, plan_to_dict(plan))

    assert result is True

    # Verify
    plan_data = await session_store.get_plan(session_id, plan_id)
    assert plan_data is not None
    assert plan_data["title"] == "Updated Title"


@pytest.mark.anyio
async def test_list_plans(session_store: SessionStore) -> None:
    """Test listing plans."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_ids = [f"plan_{fake.uuid4()}" for _ in range(3)]

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Store multiple plans
    for plan_id in plan_ids:
        plan = Plan(
            plan_id=plan_id,
            session_id=session_id,
            title=f"Plan {plan_id}",
            description="Test plan",
            steps=[],
            status=PlanStatus.pending,
        )
        await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))

    # List plans
    listed_ids = await session_store.list_plans(session_id)

    assert len(listed_ids) == 3
    assert set(listed_ids) == set(plan_ids)


@pytest.mark.anyio
async def test_delete_plan(session_store: SessionStore) -> None:
    """Test deleting a plan."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_id = f"plan_{fake.uuid4()}"

    # Create session and plan
    await session_store.get_or_create(session_id, workspace_root)
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title="Test Plan",
        description="Test",
        steps=[],
        status=PlanStatus.pending,
    )
    await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))

    # Delete plan
    result = await session_store.delete_plan(session_id, plan_id)

    assert result is True

    # Verify
    plan_data = await session_store.get_plan(session_id, plan_id)
    assert plan_data is None


@pytest.mark.anyio
async def test_set_active_plan(session_store: SessionStore) -> None:
    """Test setting active plan."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_id = f"plan_{fake.uuid4()}"

    # Create session and plan
    await session_store.get_or_create(session_id, workspace_root)
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title="Test Plan",
        description="Test",
        steps=[],
        status=PlanStatus.pending,
    )
    await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))

    # Set active plan
    result = await session_store.set_active_plan(session_id, plan_id)

    assert result is True

    # Verify
    session = await session_store.get(session_id)
    assert session is not None
    assert session.active_plan_id == plan_id
    assert session.state == "executing_plan"


@pytest.mark.anyio
async def test_get_active_plan(session_store: SessionStore) -> None:
    """Test getting active plan."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"
    plan_id = f"plan_{fake.uuid4()}"

    # Create session and plan
    await session_store.get_or_create(session_id, workspace_root)
    plan = Plan(
        plan_id=plan_id,
        session_id=session_id,
        title="Active Plan",
        description="Test",
        steps=[],
        status=PlanStatus.pending,
    )
    await session_store.store_plan(session_id, plan_id, plan_to_dict(plan))
    await session_store.set_active_plan(session_id, plan_id)

    # Get active plan
    active_plan = await session_store.get_active_plan(session_id)

    assert active_plan is not None
    assert active_plan["plan_id"] == plan_id
    assert active_plan["title"] == "Active Plan"


@pytest.mark.anyio
async def test_global_singleton() -> None:
    """Test global singleton get_session_store."""
    # Reset first
    await reset_session_store()

    # Get store
    store1 = await get_session_store()
    store2 = await get_session_store()

    # Should be same instance
    assert store1 is store2

    # Create a session in store1
    session_id = fake.uuid4()
    await store1.get_or_create(session_id, "/tmp/workspace")

    # Should be accessible from store2
    session = await store2.get(session_id)
    assert session is not None
    assert session.session_id == session_id


@pytest.mark.anyio
async def test_concurrent_singleton_initialization() -> None:
    """Test concurrent singleton initialization is thread-safe."""
    # Reset first
    await reset_session_store()

    # Get singleton concurrently
    stores = await asyncio.gather(*[get_session_store() for _ in range(10)])

    # All should be same instance
    first_store = stores[0]
    for store in stores[1:]:
        assert store is first_store


@pytest.mark.anyio
async def test_session_plans_ordered_multidict(session_store: SessionStore) -> None:
    """Test that Session.plans uses OMD and preserves insertion order."""
    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    session = await session_store.get_or_create(session_id, workspace_root)

    # Create three plans with specific IDs
    plan_z = Plan(
        plan_id="plan-z",
        session_id=session_id,
        title="Plan Z",
    )
    plan_a = Plan(
        plan_id="plan-a",
        session_id=session_id,
        title="Plan A",
    )
    plan_m = Plan(
        plan_id="plan-m",
        session_id=session_id,
        title="Plan M",
    )

    # Add plans in z, a, m order
    session.plans["plan-z"] = plan_z
    session.plans["plan-a"] = plan_a
    session.plans["plan-m"] = plan_m

    # Verify insertion order is preserved (not alphabetical)
    plan_ids = list(session.plans.keys())
    assert plan_ids == ["plan-z", "plan-a", "plan-m"]

    # Test list_plans_ordered method
    ordered_plans = session.list_plans_ordered()
    assert len(ordered_plans) == 3
    assert ordered_plans[0][0] == "plan-z"
    assert ordered_plans[1][0] == "plan-a"
    assert ordered_plans[2][0] == "plan-m"


@pytest.mark.anyio
async def test_update_plan_logs_differences(session_store: SessionStore, caplog) -> None:
    """Test that update_plan logs differences using DeepDiff."""
    import logging

    from backend.app.planning import plan_to_dict

    # Set log level to INFO to capture the log messages
    caplog.set_level(logging.INFO)

    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Create initial plan
    plan1 = Plan(
        plan_id="plan-1",
        session_id=session_id,
        title="Original Title",
        status=PlanStatus.pending,
    )

    # Store initial plan
    await session_store.store_plan(session_id, "plan-1", plan_to_dict(plan1))

    # Update plan with status change
    plan2 = attr.evolve(plan1, status=PlanStatus.in_progress)
    await session_store.update_plan(session_id, "plan-1", plan_to_dict(plan2))

    # Check that changes were logged with summary in message
    log_messages = [record.message for record in caplog.records]
    assert any(
        "Plan updated with changes" in msg and "values changed" in msg for msg in log_messages
    )


@pytest.mark.anyio
async def test_update_plan_replaces_not_appends(session_store: SessionStore) -> None:
    """Test that updating the same plan_id replaces the entry, not appends."""
    from backend.app.planning import plan_to_dict

    session_id = fake.uuid4()
    workspace_root = "/tmp/workspace"

    # Create session
    await session_store.get_or_create(session_id, workspace_root)

    # Create and store initial plan
    plan1 = Plan(
        plan_id="plan-1",
        session_id=session_id,
        title="Version 1",
        status=PlanStatus.pending,
    )
    await session_store.store_plan(session_id, "plan-1", plan_to_dict(plan1))

    # Verify initial state
    plan_ids = await session_store.list_plans(session_id)
    assert len(plan_ids) == 1
    assert plan_ids[0] == "plan-1"

    # Update the same plan_id
    plan2 = attr.evolve(plan1, title="Version 2", status=PlanStatus.in_progress)
    await session_store.update_plan(session_id, "plan-1", plan_to_dict(plan2))

    # Verify plan_id count hasn't increased (no duplicate keys)
    plan_ids_after = await session_store.list_plans(session_id)
    assert len(plan_ids_after) == 1, "Update should replace, not append duplicate key"
    assert plan_ids_after[0] == "plan-1"

    # Verify the plan was actually updated
    retrieved_plan = await session_store.get_plan(session_id, "plan-1")
    assert retrieved_plan is not None
    assert retrieved_plan["title"] == "Version 2"
    assert retrieved_plan["status"] == "in_progress"
