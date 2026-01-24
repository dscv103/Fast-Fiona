---
description: 'Generate data/task_breakdown.yaml from requirements and a high-level plan'
agent: 'Python 3.13 Automation Expert'
---

# Mission
Generate a user story + task plan that implements the requirements.

# Inputs
- High-level plan (required): {{plan}}
- Requirements YAML (preferred): {{requirements_yaml}}

# Output expectations
- Output YAML only (no Markdown fences).
- The output MUST validate against: schemas/task_breakdown.schema.json.
- Do not invent facts. Use 'TBD' where unknown.

# Rules
- Keep tasks high-leverage (typically 6–14 tasks).
- IDs must be sequential with no gaps: T-001, T-002, ...
- Each task must have a concrete deliverable and a clear description.
- Use story.traceability.requirements and task.traceability.requirements when possible.

## Cross-Reference Validation
- Verify all story.traceability.requirements IDs exist in requirements.yaml
- Verify all task.traceability.requirements IDs exist in requirements.yaml
- Verify all task.dependencies reference valid task IDs (T-00X format)
- Use empty arrays `[]` rather than omitting traceability fields

## Pre-Output Checklist
Before producing the final YAML:
1. Verify all required fields are present
2. Ensure task ID sequences have no gaps (e.g., T-001, T-002, T-003)
3. Check traceability references point to valid requirement IDs
4. Verify task dependencies reference valid task IDs
5. Confirm arrays use `[]` not null for empty values
6. Set generation_date to today's date in YYYY-MM-DD format

## Example Output Structure
```yaml
story:
  id: "US-001"
  title: "Implement User Authentication"
  epic: "User Management"
  sprint: "Sprint 1"
  points: 8
  priority: "High"
  description: "As a user, I want to securely log in so that I can access my account"
  acceptance_criteria:
    - "User can log in with email and password"
    - "Invalid credentials show error message"
    - "Successful login redirects to dashboard"
  definition_of_done:
    - "Unit tests pass"
    - "Code reviewed"
    - "Documentation updated"
  tasks:
    - id: T-001
      title: "Design authentication API"
      estimate: 2.0
      assignee: "Backend Team"
      status: "To Do"
      description: "Create RESTful endpoints for login and logout"
      dependencies: []
      subtasks: []
      deliverables: []
      traceability:
        requirements: []
  testing_requirements: []
  links: []
  source: "Product Backlog"
  traceability:
    requirements: []
generation_date: "YYYY-MM-DD"
```

# Task
Produce data/task_breakdown.yaml.
