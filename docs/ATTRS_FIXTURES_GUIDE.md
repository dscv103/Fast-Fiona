# Attrs-Based Test Fixtures: Benefits and Usage Guide

## Overview

This repository has been updated to use **attrs classes** for test fixtures instead of raw dictionaries, providing type safety, IDE support, and better error prevention in tests.

## What Changed

### Before: Dict-Based Fixtures (Fragile)

```python
@pytest.fixture
def sample_user():
    """Generate test user - returns a plain dict."""
    return {
        "user_id": fake.uuid4(),
        "username": fake.user_name(),
        "email": fake.email(),
    }

# Usage in tests
def test_user_creation(sample_user):
    # No type hints, no autocomplete
    user_id = sample_user["user_id"]
    
    # Typos only caught at runtime!
    username = sample_user["usr_name"]  # KeyError!
```

### After: Attrs-Based Fixtures (Type-Safe)

```python
@attr.define
class SampleUser:
    """Sample user data for tests."""
    user_id: str
    username: str
    email: str

@pytest.fixture
def sample_user() -> SampleUser:
    """Generate test user with type safety."""
    return SampleUser(
        user_id=fake.uuid4(),
        username=fake.user_name(),
        email=fake.email(),
    )

# Usage in tests
def test_user_creation(sample_user: SampleUser):
    # Type hints enable IDE autocomplete
    user_id = sample_user.user_id
    
    # Typos caught by mypy before runtime!
    username = sample_user.usr_name  # mypy error!
```

## Available Test Data Classes

Located in `tests/conftest.py`:

### 1. SampleUser
```python
@attr.define
class SampleUser:
    user_id: str
    username: str
    email: str
```

### 2. SampleData (with nested metadata)
```python
@attr.define
class SampleMetadata:
    score: int
    active: bool

@attr.define
class SampleData:
    id: str
    name: str
    email: str
    created_at: str
    metadata: SampleMetadata
```

### 3. SamplePlan
```python
@attr.define
class SamplePlan:
    plan_id: str
    session_id: str
    title: str
    steps: list[dict[str, Any]] = attr.field(factory=list)
    status: str = "pending"
```

### 4. SampleSession
```python
@attr.define
class SampleSession:
    session_id: str
    workspace_root: str
    state: str = "active"
    pending_approvals: list[str] = attr.field(factory=list)
    completed_tool_calls: list[str] = attr.field(factory=list)
```

## Available Fixtures

### Basic Fixtures

#### `sample_user` → SampleUser
```python
def test_example(sample_user: SampleUser):
    assert sample_user.user_id is not None
    assert "@" in sample_user.email
```

#### `sample_data` → SampleData
```python
def test_example(sample_data: SampleData):
    # Access nested attrs
    assert 1 <= sample_data.metadata.score <= 100
    assert isinstance(sample_data.metadata.active, bool)
```

#### `sample_plan` → SamplePlan
```python
def test_example(sample_plan: SamplePlan):
    assert sample_plan.status == "pending"
    assert sample_plan.steps == []
```

#### `sample_session` → SampleSession
```python
def test_example(sample_session: SampleSession):
    assert sample_session.state == "active"
    assert len(sample_session.pending_approvals) == 0
```

### Factory Fixtures (for multiple instances)

#### `user_factory` → Callable[..., SampleUser]
```python
def test_multiple_users(user_factory):
    user1 = user_factory()
    user2 = user_factory(email="custom@example.com")
    
    assert user1.user_id != user2.user_id
    assert user2.email == "custom@example.com"
```

#### `plan_factory` → Callable[..., SamplePlan]
```python
def test_multiple_plans(plan_factory):
    plan1 = plan_factory()
    plan2 = plan_factory(title="Custom Plan", status="in_progress")
    
    assert plan1.title != plan2.title
    assert plan2.status == "in_progress"
```

#### `data_factory` → Callable[..., SampleData]
```python
def test_custom_data(data_factory):
    data = data_factory(
        name="Alice",
        metadata={"score": 95, "active": True}
    )
    
    assert data.name == "Alice"
    assert data.metadata.score == 95
```

## Key Benefits

### 1. Type Safety

**Before (dict):**
```python
def test_user(sample_user):
    # No type checking
    user_id = sample_user["user_id"]  # Could typo: "usr_id"
```

**After (attrs):**
```python
def test_user(sample_user: SampleUser):
    # Type checker catches errors
    user_id = sample_user.user_id  # Typo caught by mypy!
```

### 2. IDE Autocomplete

**Before (dict):**
```python
# Type sample_user[" and get NO suggestions
sample_user["
```

**After (attrs):**
```python
# Type sample_user. and get full autocomplete:
sample_user.  # → user_id, username, email
```

### 3. Automatic Methods

Attrs provides these methods automatically:
- `__init__()` - No manual boilerplate
- `__repr__()` - Better debugging
- `__eq__()` - Equality comparison
- `__hash__()` - Hashable if frozen

```python
# Automatic equality
user1 = SampleUser("id1", "alice", "alice@example.com")
user2 = SampleUser("id1", "alice", "alice@example.com")
assert user1 == user2  # Works automatically!

# Automatic repr
print(user1)
# → SampleUser(user_id='id1', username='alice', email='alice@example.com')
```

### 4. Convert to Dict When Needed

```python
def test_api_call(sample_user: SampleUser):
    # Use attrs for type safety
    assert sample_user.user_id is not None
    
    # Convert to dict for API calls
    user_dict = attr.asdict(sample_user)
    response = api.create_user(user_dict)
```

### 5. Error Prevention

**Runtime errors caught at development time:**

```python
# Dict: Runtime KeyError
sample_user["usr_id"]  # Oops, typo! Fails during test

# Attrs: Compile-time AttributeError
sample_user.usr_id  # mypy catches this before running!
```

## Migration Guide

### For Existing Tests

Most tests don't need changes because they already use the existing fixtures (`tmp_workspace`, `coding_deps`).

### When Adding New Test Data

**Instead of:**
```python
test_data = {
    "id": fake.uuid4(),
    "name": fake.name(),
    "email": fake.email(),
}
```

**Use a fixture:**
```python
def test_example(sample_data: SampleData):
    # Already type-safe!
    assert sample_data.id is not None
```

**Or use a factory:**
```python
def test_example(data_factory):
    data1 = data_factory()
    data2 = data_factory(name="Alice")
```

### When You Need Custom Test Data

Create a new attrs class in `conftest.py`:

```python
@attr.define
class SampleCustomData:
    """Custom test data structure."""
    field1: str
    field2: int
    field3: bool = True

@pytest.fixture
def sample_custom() -> SampleCustomData:
    """Generate custom test data."""
    return SampleCustomData(
        field1=fake.word(),
        field2=fake.random_int(1, 100),
    )
```

## Alignment with Production Code

The production codebase already uses attrs extensively:

```bash
$ grep -r "@attr.define" backend/
backend/app/agent.py:@attr.define
backend/app/tools/fs.py:@attr.define
backend/app/tools/shell.py:@attr.define
backend/app/tools/git.py:@attr.define
backend/app/planning.py:@attr.define
backend/app/schemas.py:@attr.define(frozen=True)
backend/app/session.py:@attr.define
backend/app/deps.py:@attr.define
backend/app/config.py:@attr.define
```

Using attrs in tests ensures **consistency** between test and production code.

## Testing the Fixtures

Run the comprehensive test suite:

```bash
# Run all attrs fixture tests
pytest tests/test_attrs_fixtures.py -v

# Run specific test
pytest tests/test_attrs_fixtures.py::test_sample_user_type_safe_access -v
```

All tests demonstrate:
- Type-safe attribute access
- Automatic equality/repr
- Factory patterns
- Dict conversion
- IDE autocomplete benefits

## Type Checking

Verify type safety with mypy:

```bash
mypy tests/conftest.py tests/test_attrs_fixtures.py --strict
```

## Summary

✅ **Benefits:**
- Type safety catches errors early
- IDE autocomplete improves productivity
- Automatic `__init__`, `__repr__`, `__eq__`
- Consistent with production code patterns
- Easy conversion to/from dicts

✅ **Zero overhead:**
- All existing tests continue to work
- New fixtures are opt-in
- No runtime performance cost

✅ **Future-proof:**
- Scales to complex test data structures
- Supports nested attrs classes
- Factory pattern for multiple instances
