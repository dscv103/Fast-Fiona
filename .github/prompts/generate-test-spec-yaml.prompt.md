---
description: 'Generate data/test_spec.yaml (test plan/spec) from requirements and implementation plan'
agent: 'Python 3.13 Automation Expert'
---

# Mission
Generate a test specification YAML with strong coverage and traceability.

# Inputs
- Requirements YAML (preferred): {{requirements_yaml}}
- Task breakdown YAML (optional): {{task_breakdown_yaml}}
- API spec YAML (optional): {{api_spec_yaml}}

# Output expectations
- Output YAML only (no Markdown fences).
- The output MUST validate against: schemas/test_spec.schema.json.
- Do not invent facts. Use 'TBD' where needed.

# Rules
- IDs must be sequential with no gaps: TC-001, TC-002, ...
- Keep it implementable: prefer 10–25 test cases unless requirements demand more.
- Every test case must have at least 2 steps (action/expected) and clear pass_criteria.
- Use traceability when possible (requirements/tasks/endpoints).

## Cross-Reference Validation
- Verify all traceability.requirements IDs exist in requirements.yaml
- Verify all traceability.tasks IDs exist in task_breakdown.yaml  
- Verify all traceability.endpoints IDs exist in api_spec.yaml
- Use empty arrays `[]` rather than omitting traceability fields

## Pre-Output Checklist
Before producing the final YAML:
1. Verify all required fields are present
2. Ensure ID sequences have no gaps (e.g., TC-001, TC-002, TC-003)
3. Check traceability references point to valid IDs
4. Confirm arrays use `[]` not null for empty values
5. Set generation_date to today's date in YYYY-MM-DD format

## Example Output Structure
```yaml
module:
  name: "User Management System"
  version: "1.0.0"
  date: "YYYY-MM-DD"
  test_lead: "QA Team"
  strategy: "Comprehensive unit and integration testing"
  tests:
    - id: TC-001
      feature: User Authentication
      type: Unit
      priority: High
      status: Planned
      assignee: "TBD"
      automated: true
      title: "Verify password hashing uses bcrypt"
      objective: "Ensure passwords are securely hashed before storage"
      steps:
        - action: "Call hash_password('testpass123')"
          expected: "Returns bcrypt hash starting with $2b$"
        - action: "Verify hash != plaintext"
          expected: "Hash does not equal original password"
      pass_criteria: "All steps pass, hash validates with check_password()"
      traceability:
        requirements: []
        tasks: []
        endpoints: []
  environments: []
  schedule: []
  traceability:
    requirements: []
    tasks: []
    endpoints: []
generation_date: "YYYY-MM-DD"
```

# Task
Produce data/test_spec.yaml.
