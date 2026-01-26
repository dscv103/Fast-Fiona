"""Tests for planning models and functionality."""

from __future__ import annotations

import attr
import pytest
from faker import Faker

from backend.app.planning import (
    Plan,
    PlanExecutionMode,
    PlanRequest,
    PlanResponse,
    PlanStatus,
    PlanStep,
    StepAction,
)

fake = Faker()


class TestPlanStep:
    """Tests for PlanStep model."""

    def test_create_plan_step(self) -> None:
        """Test creating a basic plan step."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.create_file,
            description="Create a new file",
            file_path="src/new.py",
            content="# New file\n",
        )

        assert step.step_id
        assert step.action == StepAction.create_file
        assert step.status == PlanStatus.pending
        assert step.file_path == "src/new.py"

    def test_plan_step_mark_started(self) -> None:
        """Test marking a step as started."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.run_tests,
            description="Run tests",
        )

        assert step.status == PlanStatus.pending
        assert step.started_at is None

        step.mark_started()

        assert step.status == PlanStatus.in_progress
        assert step.started_at is not None

    def test_plan_step_mark_completed(self) -> None:
        """Test marking a step as completed."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.run_linter,
            description="Run linter",
        )
        step.mark_started()
        step.mark_completed("All checks passed")

        assert step.status == PlanStatus.completed
        assert step.completed_at is not None
        assert step.result == "All checks passed"

    def test_plan_step_mark_failed(self) -> None:
        """Test marking a step as failed."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.run_tests,
            description="Run tests",
        )
        step.mark_started()
        step.mark_failed("Tests failed with 5 errors")

        assert step.status == PlanStatus.failed
        assert step.completed_at is not None
        assert step.result == "Tests failed with 5 errors"

    def test_plan_step_mark_blocked(self) -> None:
        """Test marking a step as blocked."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.modify_file,
            description="Modify file",
            depends_on=["step_1"],
        )
        step.mark_blocked("Dependency step_1 not completed")

        assert step.status == PlanStatus.blocked
        assert step.result == "Dependency step_1 not completed"

    def test_plan_step_mark_skipped(self) -> None:
        """Test marking a step as skipped."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.delete_file,
            description="Delete file",
        )
        step.mark_skipped("File does not exist")

        assert step.status == PlanStatus.skipped
        assert step.completed_at is not None
        assert step.result == "File does not exist"

    def test_plan_step_with_shell_command(self) -> None:
        """Test step with shell command."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.run_command,
            description="Run custom command",
            command="pytest -v tests/",
            expected_exit_code=0,
        )

        assert step.command == "pytest -v tests/"
        assert step.expected_exit_code == 0

    def test_plan_step_requires_approval(self) -> None:
        """Test step requiring approval."""
        step = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.delete_file,
            description="Delete important file",
            file_path="important.py",
            requires_approval=True,
        )

        assert step.requires_approval is True


class TestPlan:
    """Tests for Plan model."""

    def test_create_plan(self) -> None:
        """Test creating a basic plan."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            description="A test plan for unit tests",
        )

        assert plan.plan_id
        assert plan.session_id
        assert plan.title == "Test Plan"
        assert plan.status == PlanStatus.pending
        assert len(plan.steps) == 0

    def test_plan_add_step(self) -> None:
        """Test adding steps to a plan."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
        )

        step = PlanStep(
            step_id="step_1",
            action=StepAction.create_file,
            description="Create file",
        )

        plan.add_step(step)

        assert len(plan.steps) == 1
        assert plan.steps[0].step_id == "step_1"

    def test_plan_get_current_step(self) -> None:
        """Test getting current step."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(step_id="step_1", action=StepAction.validate, description="Step 1"),
                PlanStep(step_id="step_2", action=StepAction.validate, description="Step 2"),
            ],
        )

        current = plan.get_current_step()
        assert current is not None
        assert current.step_id == "step_1"

    def test_plan_advance_to_next_step(self) -> None:
        """Test advancing to next step."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(step_id="step_1", action=StepAction.validate, description="Step 1"),
                PlanStep(step_id="step_2", action=StepAction.validate, description="Step 2"),
                PlanStep(step_id="step_3", action=StepAction.validate, description="Step 3"),
            ],
        )

        assert plan.current_step_index == 0

        next_step = plan.advance_to_next_step()
        assert plan.current_step_index == 1
        assert next_step is not None
        assert next_step.step_id == "step_2"

        next_step = plan.advance_to_next_step()
        assert plan.current_step_index == 2
        assert next_step is not None
        assert next_step.step_id == "step_3"

        # Advance beyond last step
        next_step = plan.advance_to_next_step()
        assert next_step is None

    def test_plan_get_step_by_id(self) -> None:
        """Test getting step by ID."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(step_id="step_1", action=StepAction.validate, description="Step 1"),
                PlanStep(step_id="step_2", action=StepAction.validate, description="Step 2"),
            ],
        )

        step = plan.get_step_by_id("step_2")
        assert step is not None
        assert step.step_id == "step_2"

        missing = plan.get_step_by_id("nonexistent")
        assert missing is None

    def test_plan_mark_started(self) -> None:
        """Test marking plan as started."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
        )

        assert plan.status == PlanStatus.pending

        plan.mark_started()

        assert plan.status == PlanStatus.in_progress

    def test_plan_mark_completed(self) -> None:
        """Test marking plan as completed."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
        )
        plan.mark_started()
        plan.mark_completed()

        assert plan.status == PlanStatus.completed

    def test_plan_mark_failed(self) -> None:
        """Test marking plan as failed."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
        )
        plan.mark_started()
        plan.mark_failed("Critical error occurred")

        assert plan.status == PlanStatus.failed
        assert plan.error_message == "Critical error occurred"

    def test_plan_get_progress(self) -> None:
        """Test getting plan progress."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(
                    step_id="step_1",
                    action=StepAction.validate,
                    description="Step 1",
                    status=PlanStatus.completed,
                ),
                PlanStep(
                    step_id="step_2",
                    action=StepAction.validate,
                    description="Step 2",
                    status=PlanStatus.in_progress,
                ),
                PlanStep(
                    step_id="step_3",
                    action=StepAction.validate,
                    description="Step 3",
                    status=PlanStatus.pending,
                ),
                PlanStep(
                    step_id="step_4",
                    action=StepAction.validate,
                    description="Step 4",
                    status=PlanStatus.failed,
                ),
            ],
        )

        progress = plan.get_progress()

        assert progress["total"] == 4
        assert progress["completed"] == 1
        assert progress["in_progress"] == 1
        assert progress["pending"] == 1
        assert progress["failed"] == 1

    def test_plan_is_complete(self) -> None:
        """Test checking if plan is complete."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(
                    step_id="step_1",
                    action=StepAction.validate,
                    description="Step 1",
                    status=PlanStatus.completed,
                ),
                PlanStep(
                    step_id="step_2",
                    action=StepAction.validate,
                    description="Step 2",
                    status=PlanStatus.pending,
                ),
            ],
        )

        assert plan.is_complete() is False

        plan.steps[1].status = PlanStatus.completed
        assert plan.is_complete() is True

    def test_plan_can_proceed_with_dependencies(self) -> None:
        """Test can_proceed with step dependencies."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(
                    step_id="step_1",
                    action=StepAction.validate,
                    description="Step 1",
                    status=PlanStatus.pending,
                ),
                PlanStep(
                    step_id="step_2",
                    action=StepAction.validate,
                    description="Step 2",
                    depends_on=["step_1"],
                    status=PlanStatus.pending,
                ),
            ],
        )

        # Can proceed with first step (no dependencies)
        assert plan.can_proceed() is True

        # Advance and check second step
        plan.steps[0].status = PlanStatus.completed
        plan.advance_to_next_step()

        # Can proceed because dependency is completed
        assert plan.can_proceed() is True

    def test_plan_update_step(self) -> None:
        """Test updating step attributes."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(
                    step_id="step_1",
                    action=StepAction.validate,
                    description="Original description",
                ),
            ],
        )

        success = plan.update_step("step_1", description="Updated description")

        assert success is True
        assert plan.steps[0].description == "Updated description"

        # Try updating non-existent step
        success = plan.update_step("nonexistent", description="Should fail")
        assert success is False

    def test_plan_invalid_dependency(self) -> None:
        """Test that plan with invalid dependency raises ValueError."""
        with pytest.raises(ValueError, match="invalid dependency 'step-999'"):
            Plan(
                plan_id=fake.uuid4(),
                session_id=fake.uuid4(),
                title="Test Plan",
                steps=[
                    PlanStep(
                        step_id="step-1",
                        action=StepAction.create_file,
                        description="Create file",
                    ),
                    PlanStep(
                        step_id="step-2",
                        action=StepAction.modify_file,
                        description="Modify file",
                        depends_on=["step-999"],  # Invalid!
                    ),
                ],
            )

    def test_plan_circular_dependency(self) -> None:
        """Test that plan with circular dependencies raises ValueError."""
        with pytest.raises(ValueError, match="Cycle detected"):
            Plan(
                plan_id=fake.uuid4(),
                session_id=fake.uuid4(),
                title="Test Plan",
                steps=[
                    PlanStep(
                        step_id="step-1",
                        action=StepAction.create_file,
                        description="Create file",
                        depends_on=["step-2"],
                    ),
                    PlanStep(
                        step_id="step-2",
                        action=StepAction.modify_file,
                        description="Modify file",
                        depends_on=["step-1"],  # Circular!
                    ),
                ],
            )

    def test_plan_circular_dependency_three_steps(self) -> None:
        """Test that plan with three-step circular dependency raises ValueError."""
        with pytest.raises(ValueError, match="Cycle detected"):
            Plan(
                plan_id=fake.uuid4(),
                session_id=fake.uuid4(),
                title="Test Plan",
                steps=[
                    PlanStep(
                        step_id="step-1",
                        action=StepAction.create_file,
                        description="Create file",
                        depends_on=["step-3"],  # Depends on step-3
                    ),
                    PlanStep(
                        step_id="step-2",
                        action=StepAction.modify_file,
                        description="Modify file",
                        depends_on=["step-1"],  # Depends on step-1
                    ),
                    PlanStep(
                        step_id="step-3",
                        action=StepAction.validate,
                        description="Validate",
                        depends_on=["step-2"],  # Depends on step-2 -> cycle!
                    ),
                ],
            )

    def test_plan_valid_dependencies(self) -> None:
        """Test that plan with valid dependencies constructs successfully."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(
                    step_id="step-1",
                    action=StepAction.create_file,
                    description="Create file",
                ),
                PlanStep(
                    step_id="step-2",
                    action=StepAction.modify_file,
                    description="Modify file",
                    depends_on=["step-1"],  # Valid dependency
                ),
                PlanStep(
                    step_id="step-3",
                    action=StepAction.run_tests,
                    description="Run tests",
                    depends_on=["step-1", "step-2"],  # Valid dependencies
                ),
            ],
        )
        assert len(plan.steps) == 3
        assert plan.steps[0].step_id == "step-1"
        assert plan.steps[1].depends_on == ["step-1"]
        assert plan.steps[2].depends_on == ["step-1", "step-2"]

    def test_plan_complex_valid_dependencies(self) -> None:
        """Test that plan with complex but valid dependency graph works."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[
                PlanStep(step_id="step-1", action=StepAction.create_file, description="Step 1"),
                PlanStep(step_id="step-2", action=StepAction.create_file, description="Step 2"),
                PlanStep(
                    step_id="step-3",
                    action=StepAction.modify_file,
                    description="Step 3",
                    depends_on=["step-1"],
                ),
                PlanStep(
                    step_id="step-4",
                    action=StepAction.modify_file,
                    description="Step 4",
                    depends_on=["step-2"],
                ),
                PlanStep(
                    step_id="step-5",
                    action=StepAction.run_tests,
                    description="Step 5",
                    depends_on=["step-3", "step-4"],  # Diamond dependency
                ),
            ],
        )
        assert len(plan.steps) == 5

    def test_plan_multiple_invalid_dependencies(self) -> None:
        """Test that plan with multiple invalid dependencies raises ValueError."""
        with pytest.raises(ValueError, match="invalid dependency"):
            Plan(
                plan_id=fake.uuid4(),
                session_id=fake.uuid4(),
                title="Test Plan",
                steps=[
                    PlanStep(
                        step_id="step-1",
                        action=StepAction.create_file,
                        description="Create file",
                        depends_on=["step-999", "step-888"],  # Multiple invalid!
                    ),
                ],
            )

    def test_plan_self_dependency(self) -> None:
        """Test that plan with self-dependency raises ValueError (cycle)."""
        with pytest.raises(ValueError, match="Cycle detected"):
            Plan(
                plan_id=fake.uuid4(),
                session_id=fake.uuid4(),
                title="Test Plan",
                steps=[
                    PlanStep(
                        step_id="step-1",
                        action=StepAction.create_file,
                        description="Create file",
                        depends_on=["step-1"],  # Self-dependency is a cycle!
                    ),
                ],
            )

    def test_plan_empty_steps_no_validation_error(self) -> None:
        """Test that plan with no steps doesn't raise validation errors."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[],
        )
        assert len(plan.steps) == 0
        assert plan.status == PlanStatus.pending


class TestPlanEnums:
    """Tests for plan-related enums."""

    def test_plan_status_values(self) -> None:
        """Test PlanStatus enum values."""
        assert PlanStatus.pending.value == "pending"
        assert PlanStatus.in_progress.value == "in_progress"
        assert PlanStatus.completed.value == "completed"
        assert PlanStatus.failed.value == "failed"
        assert PlanStatus.blocked.value == "blocked"
        assert PlanStatus.skipped.value == "skipped"

    def test_step_action_values(self) -> None:
        """Test StepAction enum values."""
        assert StepAction.create_file.value == "create_file"
        assert StepAction.modify_file.value == "modify_file"
        assert StepAction.delete_file.value == "delete_file"
        assert StepAction.run_command.value == "run_command"
        assert StepAction.run_tests.value == "run_tests"
        assert StepAction.run_linter.value == "run_linter"
        assert StepAction.git_operation.value == "git_operation"
        assert StepAction.validate.value == "validate"

    def test_plan_execution_mode_values(self) -> None:
        """Test PlanExecutionMode enum values."""
        assert PlanExecutionMode.plan_only.value == "plan_only"
        assert PlanExecutionMode.plan_and_execute.value == "plan_and_execute"
        assert PlanExecutionMode.execute_step.value == "execute_step"
        assert PlanExecutionMode.continue_plan.value == "continue_plan"


class TestPlanRequest:
    """Tests for PlanRequest model."""

    def test_create_plan_request(self) -> None:
        """Test creating a plan request."""
        request = PlanRequest(
            prompt="Add authentication to the API",
            mode=PlanExecutionMode.plan_only,
        )

        assert request.prompt == "Add authentication to the API"
        assert request.mode == PlanExecutionMode.plan_only
        assert request.plan_id is None

    def test_plan_request_with_existing_plan(self) -> None:
        """Test plan request continuing an existing plan."""
        plan_id = fake.uuid4()
        request = PlanRequest(
            prompt="Continue execution",
            mode=PlanExecutionMode.continue_plan,
            plan_id=plan_id,
        )

        assert request.plan_id == plan_id


class TestPlanResponse:
    """Tests for PlanResponse model."""

    def test_create_plan_response(self) -> None:
        """Test creating a plan response."""
        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
        )

        response = PlanResponse(
            kind="plan",
            plan=plan,
            message="Plan generated successfully",
        )

        assert response.kind == "plan"
        assert response.plan is not None
        assert response.message == "Plan generated successfully"

    def test_plan_response_with_approval(self) -> None:
        """Test plan response requiring approval."""
        response = PlanResponse(
            kind="step_result",
            requires_approval=True,
            pending_approval_step_id="step_123",
            message="Step requires approval",
        )

        assert response.requires_approval is True
        assert response.pending_approval_step_id == "step_123"


class TestPlanSerialization:
    """Tests for plan serialization/deserialization."""

    def test_plan_to_dict(self) -> None:
        """Test serializing a plan to dictionary."""
        import attr

        plan = Plan(
            plan_id="plan_123",
            session_id="session_456",
            title="Test Plan",
            description="A test plan",
            steps=[
                PlanStep(
                    step_id="step_1",
                    action=StepAction.create_file,
                    description="Create file",
                    file_path="test.py",
                ),
            ],
        )

        data = attr.asdict(plan)

        assert data["plan_id"] == "plan_123"
        assert data["session_id"] == "session_456"
        assert data["title"] == "Test Plan"
        assert len(data["steps"]) == 1
        assert data["steps"][0]["step_id"] == "step_1"

    def test_plan_from_dict(self) -> None:
        """Test deserializing a plan from dictionary."""
        from datetime import datetime

        data = {
            "plan_id": "plan_123",
            "session_id": "session_456",
            "title": "Test Plan",
            "description": "A test plan",
            "steps": [
                PlanStep(
                    step_id="step_1",
                    action=StepAction.create_file,
                    description="Create file",
                    file_path="test.py",
                )
            ],
            "status": PlanStatus.pending,
            "current_step_index": 0,
            "created_at": datetime.now(),
            "updated_at": datetime.now(),
        }

        plan = Plan(**data)

        assert plan.plan_id == "plan_123"
        assert plan.session_id == "session_456"
        assert len(plan.steps) == 1
        assert plan.steps[0].action == StepAction.create_file

    def test_plan_step_to_json(self) -> None:
        """Test serializing a step to JSON."""
        import json

        step = PlanStep(
            step_id="step_1",
            action=StepAction.run_tests,
            description="Run tests",
            command="pytest -v",
        )

        # Convert to dict, then to JSON
        step_dict = attr.asdict(step)
        # Convert enum to string for JSON serialization
        step_dict["action"] = step_dict["action"].value
        step_dict["status"] = step_dict["status"].value
        json_str = json.dumps(step_dict)

        assert "step_1" in json_str
        assert "run_tests" in json_str
        assert "pytest -v" in json_str


class TestSessionStorePlanMethods:
    """Tests for SessionStore plan storage methods."""

    def _make_valid_plan(self, plan_id: str, session_id: str, title: str = "Test Plan") -> dict:
        """Create a valid plan data dictionary with all required fields."""
        return {
            "plan_id": plan_id,
            "session_id": session_id,
            "title": title,
            "steps": [],
        }

    @pytest.mark.anyio
    async def test_store_and_get_plan(self, tmp_path) -> None:
        """Test storing and retrieving a plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        plan_data = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [],
        }

        await store.store_plan("session_1", "plan_1", plan_data)
        retrieved = await store.get_plan("session_1", "plan_1")

        assert retrieved is not None
        assert retrieved["plan_id"] == "plan_1"
        assert retrieved["title"] == "Test Plan"

    @pytest.mark.anyio
    async def test_update_plan(self, tmp_path) -> None:
        """Test updating a plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        plan_data = self._make_valid_plan("plan_1", "session_1", "Original Title")
        await store.store_plan("session_1", "plan_1", plan_data)

        updated_data = self._make_valid_plan("plan_1", "session_1", "Updated Title")
        result = await store.update_plan("session_1", "plan_1", updated_data)

        assert result is True
        retrieved = await store.get_plan("session_1", "plan_1")
        assert retrieved["title"] == "Updated Title"

    @pytest.mark.anyio
    async def test_list_plans(self, tmp_path) -> None:
        """Test listing plans in a session."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        await store.store_plan("session_1", "plan_1", self._make_valid_plan("plan_1", "session_1"))
        await store.store_plan("session_1", "plan_2", self._make_valid_plan("plan_2", "session_1"))

        plan_ids = await store.list_plans("session_1")

        assert len(plan_ids) == 2
        assert "plan_1" in plan_ids
        assert "plan_2" in plan_ids

    @pytest.mark.anyio
    async def test_delete_plan(self, tmp_path) -> None:
        """Test deleting a plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        await store.store_plan("session_1", "plan_1", self._make_valid_plan("plan_1", "session_1"))
        assert await store.get_plan("session_1", "plan_1") is not None

        result = await store.delete_plan("session_1", "plan_1")

        assert result is True
        assert await store.get_plan("session_1", "plan_1") is None

    @pytest.mark.anyio
    async def test_delete_active_plan_updates_session_state(self, tmp_path) -> None:
        """Test that deleting active plan updates session state."""
        from backend.app.session import SessionStore

        store = SessionStore()
        session = await store.get_or_create("session_1", str(tmp_path))

        await store.store_plan("session_1", "plan_1", self._make_valid_plan("plan_1", "session_1"))
        await store.set_active_plan("session_1", "plan_1")

        assert session.active_plan_id == "plan_1"
        assert session.state == "executing_plan"

        await store.delete_plan("session_1", "plan_1")

        assert session.active_plan_id is None
        assert session.state == "active"

    @pytest.mark.anyio
    async def test_set_active_plan(self, tmp_path) -> None:
        """Test setting active plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        session = await store.get_or_create("session_1", str(tmp_path))

        await store.store_plan("session_1", "plan_1", self._make_valid_plan("plan_1", "session_1"))
        result = await store.set_active_plan("session_1", "plan_1")

        assert result is True
        assert session.active_plan_id == "plan_1"
        assert session.state == "executing_plan"

    @pytest.mark.anyio
    async def test_get_active_plan(self, tmp_path) -> None:
        """Test getting active plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        plan_data = self._make_valid_plan("plan_1", "session_1", "Active Plan")
        await store.store_plan("session_1", "plan_1", plan_data)
        await store.set_active_plan("session_1", "plan_1")

        active_plan = await store.get_active_plan("session_1")

        assert active_plan is not None
        assert active_plan["title"] == "Active Plan"

    @pytest.mark.anyio
    async def test_clear_active_plan(self, tmp_path) -> None:
        """Test clearing active plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        session = await store.get_or_create("session_1", str(tmp_path))

        await store.store_plan("session_1", "plan_1", self._make_valid_plan("plan_1", "session_1"))
        await store.set_active_plan("session_1", "plan_1")

        assert session.active_plan_id == "plan_1"

        await store.set_active_plan("session_1", None)

        assert session.active_plan_id is None
        assert session.state == "active"


class TestSessionStorePlanValidation:
    """Tests for plan validation in SessionStore."""

    @pytest.mark.anyio
    async def test_store_plan_validates_required_fields(self, tmp_path) -> None:
        """Test that store_plan rejects plans missing required fields."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Missing required fields: session_id, title
        invalid_plan = {"plan_id": "plan_1"}

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.store_plan("session_1", "plan_1", invalid_plan)

    @pytest.mark.anyio
    async def test_store_plan_validates_missing_session_id(self, tmp_path) -> None:
        """Test that store_plan rejects plans missing session_id."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Missing required field: session_id
        invalid_plan = {"plan_id": "plan_1", "title": "Test Plan"}

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.store_plan("session_1", "plan_1", invalid_plan)

    @pytest.mark.anyio
    async def test_store_plan_validates_invalid_status(self, tmp_path) -> None:
        """Test that store_plan rejects plans with invalid status values."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Invalid status value
        invalid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "status": "invalid_status",
        }

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.store_plan("session_1", "plan_1", invalid_plan)

    @pytest.mark.anyio
    async def test_store_plan_validates_step_fields(self, tmp_path) -> None:
        """Test that store_plan validates step data."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Invalid step missing required fields
        invalid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [{"invalid": "step"}],  # Missing required step_id, action, description
        }

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.store_plan("session_1", "plan_1", invalid_plan)

    @pytest.mark.anyio
    async def test_store_plan_accepts_valid_plan(self, tmp_path) -> None:
        """Test that store_plan accepts a valid complete plan."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        valid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Valid Test Plan",
            "description": "A properly structured plan",
            "steps": [
                {
                    "step_id": "step_1",
                    "action": "create_file",
                    "description": "Create a new file",
                    "file_path": "test.py",
                }
            ],
            "status": "pending",
        }

        # Should not raise
        await store.store_plan("session_1", "plan_1", valid_plan)

        retrieved = await store.get_plan("session_1", "plan_1")
        assert retrieved is not None
        assert retrieved["plan_id"] == "plan_1"
        assert retrieved["title"] == "Valid Test Plan"
        assert len(retrieved["steps"]) == 1

    @pytest.mark.anyio
    async def test_update_plan_validates_data(self, tmp_path) -> None:
        """Test that update_plan validates plan data."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Store a valid plan first
        valid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [],
        }
        await store.store_plan("session_1", "plan_1", valid_plan)

        # Try to update with invalid data
        invalid_update = {"plan_id": "plan_1"}  # Missing required fields

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.update_plan("session_1", "plan_1", invalid_update)

    @pytest.mark.anyio
    async def test_store_plan_validates_step_action_enum(self, tmp_path) -> None:
        """Test that store_plan validates step action enum values."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # Invalid action enum value
        invalid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [
                {
                    "step_id": "step_1",
                    "action": "not_a_valid_action",  # Invalid enum
                    "description": "Invalid action",
                }
            ],
        }

        with pytest.raises(ValueError, match="Invalid plan data"):
            await store.store_plan("session_1", "plan_1", invalid_plan)

    @pytest.mark.anyio
    async def test_store_plan_returns_validated_data(self, tmp_path) -> None:
        """Test that get_plan returns properly structured data after validation."""
        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        plan_data = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [],
        }

        await store.store_plan("session_1", "plan_1", plan_data)
        retrieved = await store.get_plan("session_1", "plan_1")

        # Validate that the returned data includes all fields (defaults populated)
        assert retrieved is not None
        assert "plan_id" in retrieved
        assert "session_id" in retrieved
        assert "title" in retrieved
        assert "status" in retrieved  # Default value
        assert "steps" in retrieved
        assert "current_step_index" in retrieved  # Default value
        assert "created_at" in retrieved  # Default value
        assert "updated_at" in retrieved  # Default value

    @pytest.mark.anyio
    async def test_store_plan_rejects_plan_id_mismatch(self, tmp_path) -> None:
        """Test that store_plan rejects plans where plan_id parameter doesn't match data."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # plan_id in data doesn't match the parameter
        mismatched_plan = {
            "plan_id": "plan_in_data",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [],
        }

        with pytest.raises(ValueError, match="plan_id mismatch"):
            await store.store_plan("session_1", "different_key", mismatched_plan)

    @pytest.mark.anyio
    async def test_update_plan_rejects_plan_id_mismatch(self, tmp_path) -> None:
        """Test that update_plan rejects plans where plan_id parameter doesn't match data."""
        import pytest

        from backend.app.session import SessionStore

        store = SessionStore()
        await store.get_or_create("session_1", str(tmp_path))

        # First, store a valid plan
        valid_plan = {
            "plan_id": "plan_1",
            "session_id": "session_1",
            "title": "Test Plan",
            "steps": [],
        }
        await store.store_plan("session_1", "plan_1", valid_plan)

        # Try to update with mismatched plan_id
        mismatched_update = {
            "plan_id": "different_id",  # Doesn't match 'plan_1'
            "session_id": "session_1",
            "title": "Updated Plan",
            "steps": [],
        }

        with pytest.raises(ValueError, match="plan_id mismatch"):
            await store.update_plan("session_1", "plan_1", mismatched_update)


class TestComparePlans:
    """Tests for plan comparison functionality using deepdiff."""

    def test_compare_identical_plans(self) -> None:
        """Test comparing two identical plans."""
        from backend.app.planning import compare_plans

        plan = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            description="Test plan description",
            status=PlanStatus.pending,
        )

        diff = compare_plans(plan, plan)

        assert diff["has_changes"] is False
        assert len(diff["values_changed"]) == 0
        assert len(diff["items_added"]) == 0
        assert len(diff["items_removed"]) == 0

    def test_compare_plans_status_change(self) -> None:
        """Test comparing plans with status change."""
        from backend.app.planning import compare_plans

        plan1 = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            status=PlanStatus.pending,
        )

        plan2 = attr.evolve(plan1, status=PlanStatus.in_progress)

        diff = compare_plans(plan1, plan2)

        assert diff["has_changes"] is True
        assert "root['status']" in str(diff["values_changed"])

    def test_compare_plans_with_steps_added(self) -> None:
        """Test comparing plans with steps added."""
        from backend.app.planning import compare_plans

        step1 = PlanStep(
            step_id=fake.uuid4(),
            action=StepAction.create_file,
            description="Create file",
        )

        plan1 = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[],
        )

        plan2 = Plan(
            plan_id=plan1.plan_id,
            session_id=plan1.session_id,
            title=plan1.title,
            steps=[step1],
        )

        diff = compare_plans(plan1, plan2)

        assert diff["has_changes"] is True
        assert len(diff["items_added"]) > 0

    def test_compare_plans_with_title_change(self) -> None:
        """Test comparing plans with title change."""
        from backend.app.planning import compare_plans

        plan1 = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Original Title",
        )

        plan2 = attr.evolve(plan1, title="Updated Title")

        diff = compare_plans(plan1, plan2)

        assert diff["has_changes"] is True
        assert "root['title']" in str(diff["values_changed"])

    def test_compare_plans_with_step_reordering(self) -> None:
        """Test that compare_plans detects step reordering."""
        from backend.app.planning import compare_plans

        step1 = PlanStep(
            step_id="step_1",
            action=StepAction.create_file,
            description="Create file A",
        )

        step2 = PlanStep(
            step_id="step_2",
            action=StepAction.create_file,
            description="Create file B",
        )

        # Plan with steps in order: step1, step2
        plan1 = Plan(
            plan_id=fake.uuid4(),
            session_id=fake.uuid4(),
            title="Test Plan",
            steps=[step1, step2],
        )

        # Plan with same steps but reordered: step2, step1
        plan2 = Plan(
            plan_id=plan1.plan_id,
            session_id=plan1.session_id,
            title=plan1.title,
            steps=[step2, step1],
        )

        diff = compare_plans(plan1, plan2)

        # Step reordering should be detected as a change
        assert diff["has_changes"] is True
