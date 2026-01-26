"""
In-memory session management for the coding agent.

This module provides thread-safe session storage for managing agent sessions,
including tracking pending approvals, completed tool calls, and session state.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any

import attr
from boltons.dictutils import OMD

from backend.app.planning import Plan, compare_plans, plan_to_dict

# Type alias for JSON dictionary
type JsonDict = dict[str, Any]

logger = logging.getLogger(__name__)


@attr.define
class Session:
    """
    Session data for a coding agent session.

    Attributes:
        session_id: Unique identifier for the session
        workspace_root: Root directory for the workspace
        created_at: Timestamp when session was created
        last_activity: Timestamp of last activity in this session
        pending_approvals: Tool requests pending approval (tool_call_id -> request data)
        completed_tool_calls: Tool call IDs that have been executed
        state: Current session state
        plans: OrderedMultiDict of plan_id -> Plan for deterministic iteration order
        active_plan_id: Currently active plan ID (if any)
    """

    session_id: str
    workspace_root: str
    created_at: datetime
    last_activity: datetime
    pending_approvals: JsonDict = attr.field(factory=dict)
    completed_tool_calls: set[str] = attr.field(factory=set)
    state: str = attr.field(default="active")
    plans: OMD = attr.field(factory=OMD)  # Preserves insertion order
    active_plan_id: str | None = attr.field(default=None)

    @state.validator
    def _validate_state(self, attribute: attr.Attribute[str], value: str) -> None:
        """Validate that state is one of the allowed values."""
        allowed_states = {"active", "waiting_approval", "completed", "planning", "executing_plan"}
        if value not in allowed_states:
            raise ValueError(f"Invalid state '{value}'. Must be one of {allowed_states}")

    def list_plans_ordered(self) -> list[tuple[str, Plan]]:
        """
        Return plans in insertion order.

        The OMD (OrderedMultiDict) preserves insertion order, ensuring
        deterministic iteration which is important for plan execution order
        and debugging.

        Returns:
            List of (plan_id, plan) tuples in insertion order
        """
        return list(self.plans.items())


@attr.define
class SessionStore:
    """
    Async-safe in-memory storage for agent sessions.

    This class provides an async-safe singleton store for managing multiple
    concurrent agent sessions with asyncio.Lock for all operations.

    Note:
        MVP Limitation: Sessions accumulate indefinitely in memory. For production,
        implement one of:
        - Background task that removes sessions inactive for > N hours
        - LRU cache with size limits using cachetools.LRUCache
        - Explicit TTL per session with automatic expiry
        The `last_activity` timestamp is tracked to support future cleanup implementation.
    """

    _sessions: dict[str, Session] = attr.field(factory=dict, init=False)
    _lock: asyncio.Lock = attr.field(factory=asyncio.Lock, init=False)

    async def get_or_create(self, session_id: str, workspace_root: str) -> Session:
        """
        Get existing session or create a new one.

        Args:
            session_id: Unique session identifier
            workspace_root: Root directory for the workspace

        Returns:
            Session instance (existing or newly created)
        """
        async with self._lock:
            if session_id in self._sessions:
                session = self._sessions[session_id]
                session.last_activity = datetime.now()
                logger.info(
                    "Retrieved existing session",
                    extra={
                        "session_id": session_id,
                        "operation": "get_or_create",
                    },
                )
                return session

            # Create new session
            now = datetime.now()
            session = Session(
                session_id=session_id,
                workspace_root=workspace_root,
                created_at=now,
                last_activity=now,
                pending_approvals={},
                completed_tool_calls=set(),
                state="active",
            )
            self._sessions[session_id] = session
            logger.info(
                "Session created",
                extra={
                    "session_id": session_id,
                    "operation": "create_session",
                    "workspace_root": workspace_root,
                },
            )
            return session

    async def get(self, session_id: str) -> Session | None:
        """
        Get session by ID.

        Args:
            session_id: Session identifier

        Returns:
            Session instance or None if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if session:
                session.last_activity = datetime.now()
                logger.debug(
                    "Retrieved session",
                    extra={
                        "session_id": session_id,
                        "operation": "get_session",
                    },
                )
            else:
                logger.debug(
                    "Session not found",
                    extra={
                        "session_id": session_id,
                        "operation": "get_session",
                    },
                )
            return session

    async def update(self, session: Session) -> None:
        """
        Update session data.

        Args:
            session: Session instance with updated data
        """
        async with self._lock:
            if session.session_id not in self._sessions:
                logger.warning(
                    "Attempted to update non-existent session",
                    extra={
                        "session_id": session.session_id,
                        "operation": "update_session",
                    },
                )
                return

            session.last_activity = datetime.now()
            self._sessions[session.session_id] = session
            logger.debug(
                "Updated session",
                extra={
                    "session_id": session.session_id,
                    "operation": "update_session",
                    "state": session.state,
                },
            )

    async def add_pending_approval(
        self, session_id: str, tool_call_id: str, request: dict[str, Any]
    ) -> None:
        """
        Add a pending approval request to the session.

        Args:
            session_id: Session identifier
            tool_call_id: Unique identifier for the tool call
            request: Tool request data pending approval

        Raises:
            ValueError: If session does not exist
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            session.pending_approvals[tool_call_id] = request
            session.last_activity = datetime.now()
            session.state = "waiting_approval"
            logger.info(
                "Added pending approval",
                extra={
                    "session_id": session_id,
                    "operation": "add_pending_approval",
                    "tool_call_id": tool_call_id,
                },
            )

    async def resolve_approval(self, session_id: str, tool_call_id: str, result: Any) -> None:
        """
        Resolve a pending approval request.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to resolve
            result: Result of the approval (approval decision or execution result)

        Raises:
            ValueError: If session or pending approval does not exist
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            if tool_call_id not in session.pending_approvals:
                logger.warning(
                    "Tool call not in pending approvals",
                    extra={
                        "session_id": session_id,
                        "operation": "resolve_approval",
                        "tool_call_id": tool_call_id,
                    },
                )
                return

            # Remove from pending approvals
            del session.pending_approvals[tool_call_id]
            session.last_activity = datetime.now()

            # Update state if no more pending approvals
            if not session.pending_approvals:
                session.state = "active"

            logger.info(
                "Resolved approval",
                extra={
                    "session_id": session_id,
                    "operation": "resolve_approval",
                    "tool_call_id": tool_call_id,
                },
            )

    async def mark_tool_completed(self, session_id: str, tool_call_id: str) -> None:
        """
        Mark a tool call as completed.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to mark as completed

        Raises:
            ValueError: If session does not exist
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            session.completed_tool_calls.add(tool_call_id)
            session.last_activity = datetime.now()
            logger.debug(
                "Marked tool call as completed",
                extra={
                    "session_id": session_id,
                    "operation": "mark_tool_completed",
                    "tool_call_id": tool_call_id,
                },
            )

    async def is_tool_completed(self, session_id: str, tool_call_id: str) -> bool:
        """
        Check if a tool call has been completed.

        Args:
            session_id: Session identifier
            tool_call_id: Tool call identifier to check

        Returns:
            True if tool call has been completed, False otherwise
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(
                    "Session not found",
                    extra={
                        "session_id": session_id,
                        "operation": "is_tool_completed",
                    },
                )
                return False

            return tool_call_id in session.completed_tool_calls

    async def clear_session(self, session_id: str) -> None:
        """
        Clear a session and all its data.

        Args:
            session_id: Session identifier to clear
        """
        async with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                logger.info(
                    "Session cleared",
                    extra={
                        "session_id": session_id,
                        "operation": "clear_session",
                    },
                )
            else:
                logger.debug(
                    "Session not found for clearing",
                    extra={
                        "session_id": session_id,
                        "operation": "clear_session",
                    },
                )

    async def list_sessions(self) -> list[str]:
        """
        List all active session IDs.

        Returns:
            List of session IDs
        """
        async with self._lock:
            session_ids = list(self._sessions.keys())
            logger.debug(
                "Listed active sessions",
                extra={
                    "operation": "list_sessions",
                    "session_count": len(session_ids),
                },
            )
            return session_ids

    async def get_session_count(self) -> int:
        """
        Get the total number of active sessions.

        Returns:
            Number of active sessions
        """
        async with self._lock:
            return len(self._sessions)

    # Plan management methods

    def _validate_and_check_plan_id(self, plan_id: str, plan_data: JsonDict) -> Plan:
        """
        Validate plan data and check plan_id consistency.

        Args:
            plan_id: Expected plan identifier
            plan_data: Plan data as dictionary

        Returns:
            Validated Plan object

        Raises:
            ValueError: If plan_data is invalid or plan_id doesn't match
        """
        try:
            # Convert nested step dicts to PlanStep objects if needed
            from glom import glom

            from backend.app.planning import PlanStatus, PlanStep, StepAction

            steps_data = glom(plan_data, "steps", default=[])
            steps = []
            for step_data in steps_data:
                if isinstance(step_data, dict):
                    # Convert action string to enum if needed
                    action = glom(step_data, "action", default=None)
                    if isinstance(action, str):
                        step_data = {**step_data, "action": StepAction(action)}
                    # Convert status string to enum if needed
                    status = glom(step_data, "status", default=None)
                    if isinstance(status, str):
                        step_data = {**step_data, "status": PlanStatus(status)}
                    steps.append(PlanStep(**step_data))
                else:
                    steps.append(step_data)

            # Convert status string to enum if needed
            status = glom(plan_data, "status", default=None)
            if isinstance(status, str):
                plan_data = {**plan_data, "status": PlanStatus(status)}

            # Create the plan with converted steps
            validated_plan = Plan(**{**plan_data, "steps": steps})
        except (TypeError, ValueError, KeyError) as e:
            # Convert attrs errors to consistent format
            raise ValueError(f"Invalid plan data: {str(e)}") from e

        if validated_plan.plan_id != plan_id:
            raise ValueError(
                f"plan_id mismatch: parameter '{plan_id}' != data '{validated_plan.plan_id}'"
            )

        return validated_plan

    async def store_plan(self, session_id: str, plan_id: str, plan_data: JsonDict) -> None:
        """
        Store a plan in the session with validation.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier
            plan_data: Plan data as dictionary (will be validated against Plan schema)

        Raises:
            ValueError: If session does not exist or plan_data is invalid
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                raise ValueError(f"Session not found: {session_id}")

            validated_plan = self._validate_and_check_plan_id(plan_id, plan_data)

            session.plans[plan_id] = validated_plan
            session.last_activity = datetime.now()
            logger.info(
                "Stored plan",
                extra={
                    "session_id": session_id,
                    "operation": "store_plan",
                    "plan_id": plan_id,
                },
            )

    async def get_plan(self, session_id: str, plan_id: str) -> JsonDict | None:
        """
        Get a plan from the session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier

        Returns:
            Plan data as dictionary or None if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(
                    "Session not found",
                    extra={
                        "session_id": session_id,
                        "operation": "get_plan",
                    },
                )
                return None

            plan = session.plans.get(plan_id)
            if not plan:
                logger.debug(
                    "Plan not found",
                    extra={
                        "session_id": session_id,
                        "operation": "get_plan",
                        "plan_id": plan_id,
                    },
                )
                return None

            session.last_activity = datetime.now()

            # Normalize to dictionary for API compatibility and type consistency
            if isinstance(plan, Plan):
                return plan_to_dict(plan)

            if isinstance(plan, dict):
                return plan

            logger.warning(
                "Unexpected plan type",
                extra={
                    "session_id": session_id,
                    "operation": "get_plan",
                    "plan_id": plan_id,
                    "plan_type": str(type(plan)),
                },
            )
            return None

    async def update_plan(self, session_id: str, plan_id: str, plan_data: JsonDict) -> bool:
        """
        Update a plan in the session with validation.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier
            plan_data: Updated plan data (will be validated against Plan schema)

        Returns:
            True if plan was found and updated, False otherwise

        Raises:
            ValueError: If plan_data is invalid
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                logger.debug(
                    "Session not found",
                    extra={
                        "session_id": session_id,
                        "operation": "update_plan",
                    },
                )
                return False

            if plan_id not in session.plans:
                logger.debug(
                    "Plan not found",
                    extra={
                        "session_id": session_id,
                        "operation": "update_plan",
                        "plan_id": plan_id,
                    },
                )
                return False

            validated_plan = self._validate_and_check_plan_id(plan_id, plan_data)

            # Log plan differences using DeepDiff
            old_plan = session.plans.get(plan_id)
            if old_plan and isinstance(old_plan, Plan):
                diff = compare_plans(old_plan, validated_plan)
                if diff["has_changes"]:
                    # Count changes for summary
                    num_values_changed = len(diff["values_changed"])
                    num_items_added = len(diff["items_added"])
                    num_items_removed = len(diff["items_removed"])

                    logger.info(
                        f"Plan updated with changes: {num_values_changed} values changed, "
                        f"{num_items_added} items added, {num_items_removed} items removed",
                        extra={
                            "session_id": session_id,
                            "operation": "update_plan",
                            "plan_id": plan_id,
                            "has_changes": True,
                            "values_changed": diff["values_changed"],
                            "items_added": diff["items_added"],
                            "items_removed": diff["items_removed"],
                        },
                    )

            session.plans[plan_id] = validated_plan
            session.last_activity = datetime.now()
            logger.debug(
                "Updated plan",
                extra={
                    "session_id": session_id,
                    "operation": "update_plan",
                    "plan_id": plan_id,
                },
            )
            return True

    async def list_plans(self, session_id: str) -> list[str]:
        """
        List all plan IDs in a session.

        Args:
            session_id: Session identifier

        Returns:
            List of plan IDs
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return []

            return list(session.plans.keys())

    async def delete_plan(self, session_id: str, plan_id: str) -> bool:
        """
        Delete a plan from the session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier

        Returns:
            True if plan was found and deleted, False otherwise
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            if plan_id not in session.plans:
                return False

            del session.plans[plan_id]
            session.last_activity = datetime.now()

            # Clear active plan if it was deleted and update session state
            if session.active_plan_id == plan_id:
                session.active_plan_id = None
                if session.pending_approvals:
                    session.state = "waiting_approval"
                else:
                    session.state = "active"

            logger.info(
                "Deleted plan",
                extra={
                    "session_id": session_id,
                    "operation": "delete_plan",
                    "plan_id": plan_id,
                },
            )
            return True

    async def set_active_plan(self, session_id: str, plan_id: str | None) -> bool:
        """
        Set the active plan for a session.

        Args:
            session_id: Session identifier
            plan_id: Plan identifier to set as active, or None to clear

        Returns:
            True if session was found and updated, False otherwise
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            if plan_id is not None and plan_id not in session.plans:
                logger.warning(
                    "Plan not found in session",
                    extra={
                        "session_id": session_id,
                        "operation": "set_active_plan",
                        "plan_id": plan_id,
                    },
                )
                return False

            session.active_plan_id = plan_id
            session.last_activity = datetime.now()

            if plan_id:
                session.state = "executing_plan"
            else:
                session.state = "active"

            logger.debug(
                "Set active plan",
                extra={
                    "session_id": session_id,
                    "operation": "set_active_plan",
                    "plan_id": plan_id,
                },
            )
            return True

    async def get_active_plan(self, session_id: str) -> JsonDict | None:
        """
        Get the active plan for a session.

        Args:
            session_id: Session identifier

        Returns:
            Active plan data or None if no active plan
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session or not session.active_plan_id:
                return None

            plan = session.plans.get(session.active_plan_id)
            if plan is None:
                return None

            # Return as dictionary for API compatibility
            if isinstance(plan, Plan):
                return plan_to_dict(plan)

            if isinstance(plan, dict):
                return plan

            logger.warning(
                "Unexpected plan type for active plan",
                extra={
                    "session_id": session_id,
                    "operation": "get_active_plan",
                    "plan_id": session.active_plan_id,
                    "plan_type": str(type(plan)),
                },
            )
            return None


# Global singleton instance
_session_store: SessionStore | None = None
_store_lock = asyncio.Lock()


async def get_session_store() -> SessionStore:
    """
    Get the global singleton SessionStore instance.

    Returns:
        Singleton SessionStore instance
    """
    global _session_store

    # Fast path without lock for existing store
    if _session_store is not None:
        return _session_store

    # Acquire lock for initialization
    async with _store_lock:
        # Double-check after acquiring lock
        if _session_store is None:
            _session_store = SessionStore()
            logger.info(
                "Initialized global SessionStore singleton",
                extra={
                    "operation": "initialize_session_store",
                },
            )

        return _session_store


async def reset_session_store() -> None:
    """
    Reset the global session store (primarily for testing).

    Warning:
        This will clear all sessions and reset the singleton.
        Should only be used in test environments.
    """
    global _session_store

    async with _store_lock:
        _session_store = None
        logger.warning(
            "Reset global SessionStore singleton",
            extra={
                "operation": "reset_session_store",
            },
        )
