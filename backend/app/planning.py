"""
CodePlan-style repository-level planning models.

This module provides structured, machine-readable plan artifacts that
drive tool execution in the workspace. Plans are persisted in the session
store so each subsequent tool call can reference the current step.

The planning system supports:
- Plan-only mode: Generate a plan without executing
- Plan+execute mode: Generate and execute the plan step by step
- Progressive status updates for edge cases (failing tests, lint errors, etc.)

Example:
    from backend.app.planning import Plan, PlanStep, PlanStatus, StepAction

    # Create a plan
    plan = Plan(
        plan_id="plan_abc123",
        session_id="session_xyz",
        title="Add user authentication",
        steps=[
            PlanStep(
                step_id="step_1",
                action=StepAction.create_file,
                file_path="src/auth.py",
                description="Create authentication module",
            ),
            PlanStep(
                step_id="step_2",
                action=StepAction.run_command,
                command="pytest tests/test_auth.py",
                description="Run authentication tests",
            ),
        ],
    )
"""

from __future__ import annotations

import logging
from datetime import datetime
from enum import Enum
from typing import Any, Literal

import attr
from deepdiff import DeepDiff

logger = logging.getLogger(__name__)


class PlanStatus(str, Enum):
    """
    Status of a plan or plan step.

    Attributes:
        pending: Not yet started
        in_progress: Currently executing
        completed: Successfully finished
        failed: Execution failed (may be recoverable)
        blocked: Cannot proceed (e.g., missing dependency, approval needed)
        skipped: Intentionally not executed
    """

    pending = "pending"
    in_progress = "in_progress"
    completed = "completed"
    failed = "failed"
    blocked = "blocked"
    skipped = "skipped"


class StepAction(str, Enum):
    """
    Types of actions a plan step can perform.

    Attributes:
        create_file: Create a new file
        modify_file: Modify an existing file
        delete_file: Delete a file (requires approval)
        run_command: Execute a shell command
        run_tests: Run test suite (pytest, etc.)
        run_linter: Run linter (ruff, mypy, etc.)
        git_operation: Git command (status, diff, etc.)
        validate: Validation check (file exists, content matches, etc.)
    """

    create_file = "create_file"
    modify_file = "modify_file"
    delete_file = "delete_file"
    run_command = "run_command"
    run_tests = "run_tests"
    run_linter = "run_linter"
    git_operation = "git_operation"
    validate = "validate"


@attr.define
class PlanStep:
    """
    A single step in a coding plan.

    Each step represents an atomic operation that can be executed,
    validated, and potentially rolled back.

    Attributes:
        step_id: Unique identifier for this step
        action: Type of action to perform
        description: Human-readable description
        file_path: Target file (for file operations)
        content: File content or patch (for file operations)
        command: Shell command (for command operations)
        expected_exit_code: Expected exit code (for command operations)
        validation: Validation criteria (optional)
        stop_on_failure: Whether to stop plan execution on failure
        requires_approval: Whether step requires human approval
        status: Current execution status
        result: Execution result or error message
        started_at: When execution started
        completed_at: When execution completed
        depends_on: List of step IDs this step depends on
    """

    step_id: str
    action: StepAction
    description: str
    file_path: str | None = None
    content: str | None = None
    command: str | None = None
    expected_exit_code: int = 0
    validation: str | None = None
    stop_on_failure: bool = True
    requires_approval: bool = False
    status: PlanStatus = PlanStatus.pending
    result: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    depends_on: list[str] = attr.field(factory=list)

    def mark_started(self) -> None:
        """Mark the step as started."""
        self.status = PlanStatus.in_progress
        self.started_at = datetime.now()

    def mark_completed(self, result: str | None = None) -> None:
        """
        Mark the step as successfully completed.

        Args:
            result: Optional result message
        """
        self.status = PlanStatus.completed
        self.completed_at = datetime.now()
        self.result = result

    def mark_failed(self, error: str) -> None:
        """
        Mark the step as failed.

        Args:
            error: Error message describing the failure
        """
        self.status = PlanStatus.failed
        self.completed_at = datetime.now()
        self.result = error

    def mark_blocked(self, reason: str) -> None:
        """
        Mark the step as blocked.

        Args:
            reason: Reason why the step is blocked
        """
        self.status = PlanStatus.blocked
        self.result = reason

    def mark_skipped(self, reason: str | None = None) -> None:
        """
        Mark the step as skipped.

        Args:
            reason: Optional reason for skipping
        """
        self.status = PlanStatus.skipped
        self.completed_at = datetime.now()
        self.result = reason


@attr.define
class Plan:
    """
    A complete coding plan with multiple steps.

    The plan maintains state across tool calls and tracks progress
    through the steps. It supports both plan-only and plan+execute modes.
    
    **Validation:** Plan validators run at construction time and ensure all
    step dependencies reference valid step IDs and that the dependency graph
    is acyclic. Note that mutation methods like add_step() re-run validators
    to maintain consistency.

    Attributes:
        plan_id: Unique identifier for this plan
        session_id: Session this plan belongs to
        title: Short title describing the plan
        description: Detailed description of what the plan accomplishes
        steps: Ordered list of plan steps
        status: Overall plan status
        current_step_index: Index of the currently executing step
        created_at: When the plan was created
        updated_at: When the plan was last updated
        error_message: Overall error if plan failed
        metadata: Additional metadata (e.g., source issue, PR number)
    """

    plan_id: str
    session_id: str
    title: str
    description: str | None = None
    steps: list[PlanStep] = attr.field(factory=list)
    status: PlanStatus = PlanStatus.pending
    current_step_index: int = 0
    created_at: datetime = attr.field(factory=datetime.now)
    updated_at: datetime = attr.field(factory=datetime.now)
    error_message: str | None = None
    metadata: dict[str, Any] = attr.field(factory=dict)

    @steps.validator
    def _validate_step_dependencies(self, attribute: Any, value: list[PlanStep]) -> None:
        """Ensure all step dependencies reference valid step IDs.
        
        Raises:
            ValueError: If any dependency references a non-existent step ID
        """
        # Build set of valid step IDs
        step_ids = {step.step_id for step in value}
        
        # Validate each step's dependencies
        for step in value:
            for dep_id in step.depends_on:
                if dep_id not in step_ids:
                    raise ValueError(
                        f"Step '{step.step_id}' has invalid dependency '{dep_id}'. "
                        f"Valid step IDs: {sorted(step_ids)}"
                    )

    @steps.validator
    def _validate_no_cycles(self, attribute: Any, value: list[PlanStep]) -> None:
        """Ensure dependency graph has no cycles.
        
        Uses DFS to detect cycles in the dependency graph and reports the 
        actual cycle path for better debugging.
        
        Raises:
            ValueError: If a cycle is detected, with the cycle path shown
        """
        from collections import defaultdict
        
        # Build adjacency list (reversed - from dependency to dependent)
        graph: dict[str, list[str]] = defaultdict(list)
        for step in value:
            for dep in step.depends_on:
                graph[dep].append(step.step_id)
        
        # DFS cycle detection with path tracking
        visited: set[str] = set()
        rec_stack: set[str] = set()
        
        def has_cycle(node: str, path: list[str]) -> tuple[bool, list[str]]:
            """
            Depth-first search to detect cycles and return the cycle path if found.
            
            Args:
                node: Current node being visited
                path: Path from root to current node
                
            Returns:
                Tuple of (cycle_found, cycle_path)
            """
            visited.add(node)
            rec_stack.add(node)
            path = path + [node]
            
            for neighbor in graph.get(node, []):
                if neighbor not in visited:
                    cycle_found, cycle_path = has_cycle(neighbor, path)
                    if cycle_found:
                        return True, cycle_path
                elif neighbor in rec_stack:
                    # Found a back edge; reconstruct the cycle path from neighbor to current node
                    try:
                        cycle_start = path.index(neighbor)
                    except ValueError:
                        # Fallback: if neighbor is unexpectedly not in path, report a minimal cycle
                        return True, [neighbor, node, neighbor]
                    return True, path[cycle_start:] + [neighbor]
            
            rec_stack.remove(node)
            return False, []
        
        # Check all nodes for cycles
        for step in value:
            if step.step_id not in visited:
                cycle_found, cycle_path = has_cycle(step.step_id, [])
                if cycle_found:
                    cycle_str = " → ".join(cycle_path) if cycle_path else step.step_id
                    raise ValueError(
                        f"Cycle detected in plan dependencies: {cycle_str}"
                    )

    def get_current_step(self) -> PlanStep | None:
        """
        Get the current step to execute.

        Returns:
            Current PlanStep or None if no more steps
        """
        if 0 <= self.current_step_index < len(self.steps):
            return self.steps[self.current_step_index]
        return None

    def get_step_by_id(self, step_id: str) -> PlanStep | None:
        """
        Get a step by its ID.

        Args:
            step_id: The step identifier

        Returns:
            PlanStep or None if not found
        """
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None

    def advance_to_next_step(self) -> PlanStep | None:
        """
        Advance to the next step.

        Returns:
            Next PlanStep or None if plan is complete
        """
        self.current_step_index += 1
        self.updated_at = datetime.now()
        return self.get_current_step()

    def mark_started(self) -> None:
        """Mark the plan as started."""
        self.status = PlanStatus.in_progress
        self.updated_at = datetime.now()

    def mark_completed(self) -> None:
        """Mark the plan as completed."""
        self.status = PlanStatus.completed
        self.updated_at = datetime.now()

    def mark_failed(self, error: str) -> None:
        """
        Mark the plan as failed.

        Args:
            error: Error message describing the failure
        """
        self.status = PlanStatus.failed
        self.error_message = error
        self.updated_at = datetime.now()

    def mark_blocked(self, reason: str) -> None:
        """
        Mark the plan as blocked.

        Args:
            reason: Reason why the plan is blocked
        """
        self.status = PlanStatus.blocked
        self.error_message = reason
        self.updated_at = datetime.now()

    def get_pending_steps(self) -> list[PlanStep]:
        """
        Get all pending steps.

        Returns:
            List of steps with pending status
        """
        return [s for s in self.steps if s.status == PlanStatus.pending]

    def get_completed_steps(self) -> list[PlanStep]:
        """
        Get all completed steps.

        Returns:
            List of steps with completed status
        """
        return [s for s in self.steps if s.status == PlanStatus.completed]

    def get_failed_steps(self) -> list[PlanStep]:
        """
        Get all failed steps.

        Returns:
            List of steps with failed status
        """
        return [s for s in self.steps if s.status == PlanStatus.failed]

    def get_progress(self) -> dict[str, int]:
        """
        Get progress summary.

        Returns:
            Dictionary with counts of steps by status
        """
        return {
            "total": len(self.steps),
            "pending": len([s for s in self.steps if s.status == PlanStatus.pending]),
            "in_progress": len([s for s in self.steps if s.status == PlanStatus.in_progress]),
            "completed": len([s for s in self.steps if s.status == PlanStatus.completed]),
            "failed": len([s for s in self.steps if s.status == PlanStatus.failed]),
            "blocked": len([s for s in self.steps if s.status == PlanStatus.blocked]),
            "skipped": len([s for s in self.steps if s.status == PlanStatus.skipped]),
        }

    def is_complete(self) -> bool:
        """
        Check if the plan is complete (all steps finished).

        Returns:
            True if all steps are in a terminal state
        """
        terminal_statuses = {
            PlanStatus.completed,
            PlanStatus.failed,
            PlanStatus.skipped,
        }
        return all(s.status in terminal_statuses for s in self.steps)

    def can_proceed(self) -> bool:
        """
        Check if the plan can proceed to the next step.

        Returns:
            True if there are pending steps and no blocking failures
        """
        if self.status in {PlanStatus.failed, PlanStatus.blocked}:
            return False

        current = self.get_current_step()
        if current is None:
            return False

        # Check dependencies
        for dep_id in current.depends_on:
            dep_step = self.get_step_by_id(dep_id)
            if dep_step is None:
                return False
            if dep_step.status != PlanStatus.completed:
                return False

        return True

    def add_step(self, step: PlanStep) -> None:
        """
        Add a step to the plan and re-run validation.
        
        This method validates that the new step's dependencies reference
        valid step IDs and that adding it doesn't create cycles.

        Args:
            step: The step to add
            
        Raises:
            ValueError: If adding the step would create invalid dependencies or cycles
        """
        # Create a temporary list with the new step to validate
        new_steps = self.steps + [step]
        
        # Run validators manually on the new steps list
        self._validate_step_dependencies(None, new_steps)
        self._validate_no_cycles(None, new_steps)
        
        # If validation passed, add the step
        self.steps.append(step)
        self.updated_at = datetime.now()

    def update_step(self, step_id: str, **kwargs: Any) -> bool:
        """
        Update a step's attributes.

        Args:
            step_id: The step identifier
            **kwargs: Attributes to update

        Returns:
            True if step was found and updated and the update passed validation.
        """
        step = self.get_step_by_id(step_id)
        if step is None:
            return False

        try:
            # Use attrs.evolve to create a validated copy with updates
            updated_step = attr.evolve(step, **kwargs)
        except Exception:
            logger.exception(
                "Failed to update plan step",
                extra={
                    "plan_id": self.plan_id,
                    "session_id": self.session_id,
                    "step_id": step_id,
                    # Log only the keys being updated, not the values, to prevent
                    # leaking sensitive data like commands or content
                    "updated_fields": list(kwargs.keys()),
                },
            )
            return False

        # Replace the existing step in the list with the validated copy.
        for idx, existing_step in enumerate(self.steps):
            if existing_step is step:
                self.steps[idx] = updated_step
                break

        self.updated_at = datetime.now()
        return True


class PlanExecutionMode(str, Enum):
    """
    Execution mode for plan processing.

    Attributes:
        plan_only: Generate plan without executing
        plan_and_execute: Generate and execute the plan
        execute_step: Execute a single step
        continue_plan: Continue executing from current step
    """

    plan_only = "plan_only"
    plan_and_execute = "plan_and_execute"
    execute_step = "execute_step"
    continue_plan = "continue_plan"


@attr.define
class PlanRequest:
    """
    Request to create or execute a plan.

    Attributes:
        prompt: Natural language description of what to accomplish
        mode: Execution mode
        plan_id: Existing plan ID (for continue/execute_step modes)
        step_id: Specific step to execute (for execute_step mode)
    """

    prompt: str
    mode: PlanExecutionMode = PlanExecutionMode.plan_only
    plan_id: str | None = None
    step_id: str | None = None


@attr.define
class PlanResponse:
    """
    Response from plan operations.

    Attributes:
        kind: Response type (plan, step_result, error)
        plan: The plan (for plan_only mode or initial creation)
        step_result: Result of step execution (for execute modes)
        message: Human-readable message
        requires_approval: Whether approval is needed to continue
        pending_approval_step_id: Step ID requiring approval
    """

    kind: Literal["plan", "step_result", "error"] = "plan"
    plan: Plan | None = None
    step_result: dict[str, Any] | None = None
    message: str | None = None
    requires_approval: bool = False
    pending_approval_step_id: str | None = None


def plan_to_dict(plan: Plan) -> dict[str, Any]:
    """
    Convert Plan object to dictionary with proper enum/datetime serialization.
    
    This utility handles the conversion of attrs classes to dictionaries,
    ensuring that enums are serialized to their string values and datetimes
    are converted to ISO format strings.
    
    Args:
        plan: Plan object to serialize
        
    Returns:
        Dictionary representation of the plan with all values serialized
    """
    from datetime import datetime
    from enum import Enum
    
    def convert_value(inst: Any, field: Any, value: Any) -> Any:
        if isinstance(value, Enum):
            return value.value
        elif isinstance(value, datetime):
            return value.isoformat()
        return value
    
    return attr.asdict(plan, value_serializer=convert_value)


def step_to_dict(step: PlanStep) -> dict[str, Any]:
    """
    Convert PlanStep object to dictionary with proper enum/datetime serialization.
    
    This utility handles the conversion of PlanStep attrs classes to dictionaries,
    ensuring that enums are serialized to their string values and datetimes
    are converted to ISO format strings.
    
    Args:
        step: PlanStep object to serialize
        
    Returns:
        Dictionary representation of the step with all values serialized
    """
    from datetime import datetime
    from enum import Enum
    
    def convert_value(inst: Any, field: Any, value: Any) -> Any:
        if isinstance(value, Enum):
            return value.value
        elif isinstance(value, datetime):
            return value.isoformat()
        return value
    
    return attr.asdict(step, value_serializer=convert_value)


def compare_plans(old_plan: Plan, new_plan: Plan) -> dict[str, Any]:
    """
    Compare two plans and return detailed differences.
    
    Uses DeepDiff to provide meaningful comparison of plan structure,
    including changes to status, steps, and metadata.
    
    Args:
        old_plan: Original plan for comparison
        new_plan: Updated plan for comparison
        
    Returns:
        Dictionary with comparison results:
        - has_changes: Boolean indicating if any changes detected
        - values_changed: Dict of changed field paths and their old/new values
        - items_added: Dict of added items (e.g., new steps)
        - items_removed: Dict of removed items
        - type_changes: Dict of fields that changed type
        
    Example:
        >>> old = Plan(plan_id="p1", session_id="s1", title="Test", status=PlanStatus.pending)
        >>> new = attr.evolve(old, status=PlanStatus.in_progress)
        >>> diff = compare_plans(old, new)
        >>> diff["has_changes"]
        True
        >>> "root['status']" in str(diff["values_changed"])
        True
    """
    # Convert plans to dictionaries for comparison
    old_dict = plan_to_dict(old_plan)
    new_dict = plan_to_dict(new_plan)
    
    # Perform deep comparison, ignoring order for lists where order doesn't matter semantically
    diff = DeepDiff(
        old_dict,
        new_dict,
        ignore_order=True,
        verbose_level=2,  # Include both old and new values
    )
    
    return {
        "has_changes": bool(diff),
        "values_changed": diff.get("values_changed", {}),
        "items_added": diff.get("iterable_item_added", {}),
        "items_removed": diff.get("iterable_item_removed", {}),
        "type_changes": diff.get("type_changes", {}),
    }
