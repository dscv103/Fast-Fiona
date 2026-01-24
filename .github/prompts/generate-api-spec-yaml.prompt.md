---
description: 'Generate data/api_spec.yaml (API contract) from requirements and a high-level plan'
agent: 'Python 3.13 Automation Expert'
---

# Mission
Create a stable, minimal API contract YAML that can be rendered to OpenAPI via templates/api_contract_template.yaml.j2.

# Inputs
- High-level plan (required): {{plan}}
- Requirements YAML (optional but preferred): {{requirements_yaml}}

# Output expectations
- Output YAML only (no Markdown fences).
- The output MUST validate against: schemas/api_spec.schema.json.
- Do not invent endpoints not implied by the plan/requirements. Use 'TBD' descriptions when unclear.

# Rules
- endpoints[*].id sequential with no gaps: OP-001, OP-002, ...
- Keep it small (typically 2–8 endpoints).
- Every endpoint must include a success response and tags.

## Cross-Reference Validation
- Verify all endpoint.traceability.requirements IDs exist in requirements.yaml
- Verify all endpoint.request_body.schema references exist in api.schemas
- Verify all endpoint.responses.*.schema references exist in api.schemas
- Use empty arrays `[]` rather than omitting traceability fields

## Pre-Output Checklist
Before producing the final YAML:
1. Verify all required fields are present
2. Ensure endpoint ID sequences have no gaps (e.g., OP-001, OP-002, OP-003)
3. Check schema references are valid (schemas defined in api.schemas)
4. Verify traceability references point to valid requirement IDs
5. Confirm arrays use `[]` not null for empty values
6. Ensure all endpoints have at least one tag

## Example Output Structure
```yaml
api:
  title: "User Management API"
  version: "1.0.0"
  description: "RESTful API for user account management"
  contact:
    name: "API Team"
    email: "api@example.com"
  servers:
    - url: "https://api.example.com/v1"
      description: "Production server"
  tags:
    - name: "users"
      description: "User account operations"
  endpoints:
    - id: OP-001
      path: "/users"
      method: "post"
      summary: "Create new user"
      description: "Register a new user account"
      operation_id: "createUser"
      tags:
        - "users"
      request_body:
        required: true
        schema: "UserCreateRequest"
      responses:
        success:
          code: "201"
          description: "User created successfully"
          schema: "UserResponse"
        errors: []
      security: []
      traceability:
        requirements: []
  schemas:
    - name: "UserCreateRequest"
      type: "object"
      description: "Request body for creating a user"
      required:
        - "email"
        - "password"
      properties:
        - name: "email"
          type: "string"
          format: "email"
          description: "User's email address"
        - name: "password"
          type: "string"
          format: "password"
          description: "User's password (min 8 characters)"
    - name: "UserResponse"
      type: "object"
      description: "User account information"
      required:
        - "id"
        - "email"
      properties:
        - name: "id"
          type: "string"
          format: "uuid"
          description: "Unique user identifier"
        - name: "email"
          type: "string"
          format: "email"
          description: "User's email address"
  security_schemes: []
```

# Task
Produce data/api_spec.yaml.
