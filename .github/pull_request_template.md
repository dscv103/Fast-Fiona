<!--
PR TEMPLATE: Copilot Code Review (AI-agent oriented)

How to use:
- Select this template when opening the PR (or use the template query parameter).
- Keep sections short, concrete, and testable; avoid prose.
-->

# Summary
<!-- 1–3 sentences. What changed and why? -->
- 

## Linked work
<!-- Prefer spec-driven traceability -->
- Issue(s): #
- Spec: (link/path)
- Plan: (link/path)
- Tasks: (link/path)

## Change type
<!-- Keep as checkboxes to reduce ambiguity -->
- [ ] Feature
- [ ] Bug fix
- [ ] Refactor (no behavior change)
- [ ] Docs only
- [ ] Build/CI/Tooling

## What changed (diff map)
<!-- Make review easy: list important files and the intent behind each change. -->
| Area | File(s) / Module(s) | Intent |
|------|----------------------|--------|
|  |  |  |
|  |  |  |

## Acceptance criteria coverage
<!-- Copy/paste the issue AC and map each item to code/tests/docs in THIS PR -->
- AC1: … → Implemented in: … / Tested in: …
- AC2: … → Implemented in: … / Tested in: …
- AC3: … → Implemented in: … / Tested in: …

## Task decomposition (spec-driven)
<!--
Decomposed tasks should be derived from the plan/contracts.
Mark parallelizable tasks with [P] and note dependencies.
Check items should reflect what this PR actually completed.
-->
### Phase 0 — Preconditions / gates
- [ ] Spec has no blocking ambiguities (no unresolved [NEEDS CLARIFICATION]).
- [ ] Contracts/schemas updated (if applicable).
- [ ] Failing test added first (for bugs) OR behavior locked in with tests.

### Phase 1 — Foundation (sequential)
- [ ] Update/introduce data model(s): …
- [ ] Update/introduce API contract(s): …
- [ ] Add/adjust contract tests: …

### Phase 2 — Implementation (parallelizable where possible)
- [ ] [P] Backend implementation: …
- [ ] [P] Frontend implementation (if applicable): …
- [ ] [P] Unit tests: …
- [ ] [P] Docs updates (if applicable): …

### Phase 3 — Integration / validation (sequential)
- [ ] Wire integration points / adapters
- [ ] Integration/E2E tests added/updated
- [ ] Lint/typecheck pass
- [ ] Full test suite pass

## How to test
<!-- Exact commands. Include seed data and env vars if needed. -->
1. 
2.
3.

### Evidence
<!-- Paste command outputs or link to CI run -->
- CI run: (link)
- Local test output: (paste summary)

## Risk assessment
<!-- Help Copilot + humans focus on high-risk areas. -->
- Risk level: [Low/Medium/High]
- Blast radius: (modules / user flows touched)
- Backward compatibility: (yes/no; explain)
- Performance considerations: (hot paths, DB queries, network calls)
- Security/privacy considerations: (authz, injection, secrets, PII)

## Rollout / observability (if applicable)
- Feature flag: (name / default)
- Metrics/logs added: (what and where)
- Alerts/dashboards updated: (link)
- Migration/rollback plan: (if applicable)

---

# Copilot review instructions (for AI reviewer)
<!--
These are explicit instructions to GitHub Copilot code review.
They’re also useful to human reviewers.
-->
Please review this PR and leave *actionable*, *non-duplicative* comments.

## Review goals (priority order)
1. Correctness vs Acceptance Criteria: Does the code satisfy “Acceptance criteria coverage”?
2. Security: authz/authn, input validation, injection, secrets, PII handling.
3. Reliability: error handling, null/edge cases, retries/timeouts, idempotency.
4. Test quality: missing cases, flaky patterns, assertions too weak, coverage gaps.
5. Maintainability: unclear names, dead code, duplication, surprising side effects.
6. Performance: unnecessary allocations, N+1 queries, hot-path regressions.

## Output format requested
- Group feedback by theme (Correctness / Security / Tests / Maintainability / Performance).
- For each issue: include file path + a quoted snippet (or describe location) + a concrete fix suggestion.
- If something is unclear, ask a direct question instead of assuming.
