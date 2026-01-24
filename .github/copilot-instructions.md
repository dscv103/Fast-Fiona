# Python 3.13 Development Standards with Modern Libraries

## Environment
- Python version: 3.13+
- Target runtime: Python 3.13 with free-threading support (PEP 703)
- Use built-in type hints instead of typing module imports
- Dependencies managed via requirements.txt
- Streamlit for Web UI framework
- SQLAlchemy 2.x for Database ORM
- SQLite 3.x for Embedded database

## Modern Library Stack

### Data Structures & Classes (attrs)
- Use `attrs` for data classes instead of manual boilerplate
- Never write `__init__`, `__repr__`, `__eq__` manually
- Pattern: `@attr.define` for clean, explicit data containers
- Validation built into class definitions

### Utilities & Helpers (boltons)
- Use boltons for missing stdlib utilities
- OMD (OrderedMultiDict) for deterministic dictionary operations
- Avoid reinventing wheels - check boltons first

### Iteration (more-itertools)
- Use `more_itertools.chunked()` for batch processing
- Use `windowed()` for sliding window operations
- Use `partition()` for splitting iterables
- Make iteration intent explicit and bug-free

### Resilience (retry)
- Decorate flaky operations with `@retry(tries=4, delay=2)`
- Always retry network calls, API requests, file I/O
- Use exponential backoff for production systems

### Data Validation (deepdiff)
- Use DeepDiff for config comparisons and audits
- Compare payloads, snapshots, and state changes
- Log meaningful differences, not just boolean equality

### Data Extraction (glom)
- Use glom for nested data extraction from APIs
- Pattern: `glom(data, "path.to.field")` instead of defensive dict navigation
- Zero try-except blocks for missing keys

### Performance (cachetools)
- Use `@cached(TTLCache(maxsize=100, ttl=300))` for expensive functions
- Cache API calls, database queries, computations
- Never compute the same thing twice

### Testing (faker)
- Use Faker for realistic test data generation
- Never hardcode dummy data
- Generate emails, names, addresses, timestamps dynamically

### Concurrency (filelock, anyio)
- Use FileLock for concurrent script safety
- Use anyio for async operations without framework lock-in
- Prevent race conditions with file locking

### User Interfaces (rich/textual)
- Use rich.progress for progress bars
- Use rich.console for structured output
- Add visibility to long-running automation

## Code Standards

### Type Hints (Python 3.13)
```python
# Use native syntax
def process(data: list[dict[str, Any]]) -> dict[str, int | float]:
    ...

# Union types with |
def handle(value: str | bytes | None) -> bool:
    ...

# Type parameter defaults
class Stack[T = int]:
    items: list[T]
```

### Class Definitions (attrs)
```python
import attr

@attr.define
class JobConfig:
    retries: int = 3
    timeout: float = 5.0
    notify: bool = True
    api_url: str = attr.field(validator=attr.validators.instance_of(str))
```

### Iteration Patterns (more-itertools)
```python
from more_itertools import chunked, windowed

# Batch processing
for batch in chunked(items, 100):
    process_batch(batch)

# Sliding window
for window in windowed(data, 3):
    analyze_window(window)
```

### Retry Logic (retry)
```python
from retry import retry

@retry(tries=4, delay=2, backoff=2)
def fetch_api_data(url: str) -> dict:
    return requests.get(url).json()
```

### Data Extraction (glom)
```python
from glom import glom

# Extract nested fields safely
email = glom(api_response, "user.profile.contact.email", default="N/A")
ids = glom(data, ["items", [("id", "name")]])
```

### Caching (cachetools)
```python
from cachetools import cached, TTLCache

cache = TTLCache(maxsize=100, ttl=300)

@cached(cache)
def expensive_computation(x: int) -> float:
    # Heavy calculation here
    return result
```

### Concurrency Safety (filelock)
```python
from filelock import FileLock

with FileLock("shared_resource.lock"):
    # Safe concurrent access
    write_to_shared_file()
```

### Data Comparison (deepdiff)
```python
from deepdiff import DeepDiff

old_config = {"api": "v1", "timeout": 30}
new_config = {"api": "v2", "timeout": 30}
diff = DeepDiff(old_config, new_config, ignore_order=True)
print(f"Changes detected: {diff}")
```

### Test Data Generation (faker)
```python
from faker import Faker

fake = Faker()

def generate_test_users(count: int) -> list[dict]:
    return [
        {
            "id": fake.uuid4(),
            "name": fake.name(),
            "email": fake.email(),
            "created_at": fake.date_time_this_year()
        }
        for _ in range(count)
    ]
```

### Async Operations (anyio)
```python
import anyio

async def fetch_multiple(urls: list[str]) -> list[dict]:
    async with anyio.create_task_group() as tg:
        for url in urls:
            tg.start_soon(fetch_url, url)
```

### Progress Tracking (rich)
```python
from rich.progress import track
from rich.console import Console

console = Console()

for item in track(items, description="Processing..."):
    process(item)

console.print("[green]✓[/green] Processing complete")
```

## Project Philosophy

> The best automation code isn't clever. It's boring and hard to break.

- Prefer libraries over custom implementations
- Make code obvious, not concise
- Eliminate defensive coding with better tools
- Write code that's hard to misuse

## Build and Test

### Dependencies
```bash
# Core libraries
pip install attrs boltons more-itertools retry deepdiff glom cachetools faker filelock anyio rich

# Development
pip install pytest mypy ruff black
```

### Validation Commands
```bash
# Type checking
mypy --python-version 3.13 --strict src/

# Linting
ruff check .

# Formatting
black src/ tests/

# Testing
pytest tests/ -v --cov=src
```

### Always Run Before Commit
1. `black .` - Format code
2. `ruff check . --fix` - Fix linting issues
3. `mypy src/` - Type check
4. `pytest` - Run tests

## Anti-Patterns to Avoid

❌ Manual class boilerplate (use attrs)
❌ Manual retry loops (use @retry)
❌ Defensive dict navigation (use glom)
❌ Hardcoded test data (use faker)
❌ Manual caching logic (use cachetools)
❌ Custom iteration utilities (use more-itertools)
❌ Unprotected concurrent file access (use filelock)
❌ Framework-specific async (use anyio)

### Examples of What NOT to Do

#### ❌ BAD: Manual class definition
```python
class Config:
    def __init__(self, host, port, timeout=30):
        self.host = host
        self.port = port
        self.timeout = timeout

    def __repr__(self):
        return f"Config(host={self.host}, port={self.port}, timeout={self.timeout})"

    def __eq__(self, other):
        if not isinstance(other, Config):
            return False
        return self.host == other.host and self.port == other.port
```

#### ✅ GOOD: Using attrs
```python
import attr

@attr.define
class Config:
    host: str
    port: int
    timeout: int = 30
```

#### ❌ BAD: Manual retry logic
```python
def fetch_data(url):
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = requests.get(url)
            return response.json()
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** attempt)
```

#### ✅ GOOD: Using retry decorator
```python
from retry import retry

@retry(tries=3, delay=2, backoff=2)
def fetch_data(url: str) -> dict:
    response = requests.get(url)
    response.raise_for_status()
    return response.json()
```

#### ❌ BAD: Defensive dict navigation
```python
def get_user_email(data):
    try:
        return data["response"]["user"]["profile"]["email"]
    except (KeyError, TypeError):
        try:
            return data.get("user", {}).get("email")
        except:
            return None
```

#### ✅ GOOD: Using glom
```python
from glom import glom

def get_user_email(data: dict) -> str | None:
    return glom(data, "response.user.profile.email", default=None)
```

#### ❌ BAD: Manual caching
```python
_cache = {}

def expensive_function(x):
    if x in _cache:
        return _cache[x]
    result = compute(x)
    _cache[x] = result
    return result
```

#### ✅ GOOD: Using cachetools
```python
from cachetools import cached, TTLCache

@cached(TTLCache(maxsize=100, ttl=300))
def expensive_function(x: int) -> float:
    return compute(x)
```

## Code Review Checklist

Before submitting code, verify:

- [ ] All classes use `@attr.define` instead of manual `__init__`
- [ ] All network/IO operations use `@retry` decorator
- [ ] All nested data extraction uses `glom`
- [ ] All expensive operations use `@cached`
- [ ] All batch processing uses `more_itertools.chunked()`
- [ ] All concurrent file access uses `FileLock`
- [ ] All test data uses `Faker` instead of hardcoded values
- [ ] All comparisons use `DeepDiff` for meaningful output
- [ ] All functions have type hints (Python 3.13 syntax)
- [ ] Code passes `mypy --strict`
- [ ] Code passes `ruff check`
- [ ] Code passes `black --check`
- [ ] All tests pass with `pytest`

## Standard File Structure

Every Python module should follow this template:

```python
"""
Module description.

This module provides functionality for...
"""
from __future__ import annotations

import attr
from retry import retry
from glom import glom
from cachetools import cached, TTLCache
from more_itertools import chunked
from typing import Any


# Configuration
@attr.define
class ModuleConfig:
    """Configuration for this module."""
    setting1: str
    setting2: int = 10
    enabled: bool = True


# Caching setup
cache = TTLCache(maxsize=100, ttl=300)


# Core functions
@cached(cache)
def cached_operation(param: str) -> dict[str, Any]:
    """Expensive operation with caching."""
    return compute_result(param)


@retry(tries=3, delay=1, backoff=2)
def resilient_operation(url: str) -> dict[str, Any]:
    """Operation that might fail temporarily."""
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def process_batch_data(items: list[dict]) -> list[dict]:
    """Process data in batches."""
    results = []
    for batch in chunked(items, 100):
        processed = [transform(item) for item in batch]
        results.extend(processed)
    return results


def extract_nested_data(data: dict) -> list[str]:
    """Extract nested data safely."""
    return glom(data, ["items", ["id"]], default=[])
```

## Testing Standards

Every module must include comprehensive tests:

```python
"""Tests for module."""
import pytest
from faker import Faker

fake = Faker()


@pytest.fixture
def sample_data():
    """Generate test data using faker."""
    return {
        "id": fake.uuid4(),
        "name": fake.name(),
        "email": fake.email(),
        "created_at": fake.iso8601()
    }


def test_operation_success(sample_data):
    """Test successful operation."""
    result = process_data(sample_data)
    assert result["success"] is True
    assert "id" in result


def test_operation_retry():
    """Test retry behavior."""
    # Function should retry automatically
    result = resilient_operation("https://api.example.com/data")
    assert result is not None


def test_caching():
    """Test caching behavior."""
    # First call computes
    result1 = cached_operation("test")
    # Second call retrieves from cache
    result2 = cached_operation("test")
    assert result1 == result2
```

## Performance Guidelines

### Caching Strategy
- Cache API responses: TTL 5-10 minutes
- Cache database queries: TTL 1-5 minutes
- Cache computations: TTL 10-30 minutes
- Use LRU cache for bounded memory usage

### Batch Processing
- Default batch size: 100 items
- Database operations: 500-1000 items per batch
- API calls: 10-50 items per batch
- Memory-intensive: 10-20 items per batch

### Retry Strategy
- Network operations: 3-5 retries, exponential backoff
- Database operations: 3 retries, 1-2 second delay
- External APIs: 4-5 retries, respect rate limits
- File operations: 2-3 retries, 0.5-1 second delay

## Security Considerations

### Validation
```python
import attr

@attr.define
class SecureConfig:
    api_key: str = attr.field(repr=False)  # Hide in logs
    host: str = attr.field(validator=attr.validators.matches_re(r'^https://'))
    timeout: int = attr.field(validator=attr.validators.in_(range(1, 301)))
```

### Locking
```python
from filelock import FileLock, Timeout

try:
    with FileLock("critical.lock", timeout=10):
        modify_sensitive_data()
except Timeout:
    logger.error("Could not acquire lock - another process is running")
```

## Logging Standards

```python
from rich.console import Console
from rich.logging import RichHandler
import logging

# Setup rich logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True)]
)

logger = logging.getLogger(__name__)
console = Console()

# Usage
logger.info("Processing started")
console.print("[green]✓[/green] Task completed successfully")
```

## Documentation Requirements

Every public function must have:

1. **Docstring** with description
2. **Type hints** for all parameters and return values
3. **Examples** in docstring for complex functions
4. **Raises** section for expected exceptions

```python
from typing import Any

def process_data(
    data: list[dict[str, Any]],
    batch_size: int = 100,
    validate: bool = True
) -> dict[str, list[Any]]:
    """
    Process data in batches with optional validation.

    Args:
        data: List of dictionaries to process
        batch_size: Number of items per batch (default: 100)
        validate: Whether to validate items before processing

    Returns:
        Dictionary with 'success' and 'failed' lists

    Raises:
        ValueError: If batch_size is less than 1
        TypeError: If data is not a list of dictionaries

    Examples:
        >>> data = [{"id": 1, "value": "test"}]
        >>> result = process_data(data, batch_size=50)
        >>> print(result["success"])
        [{"id": 1, "value": "test", "processed": True}]
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")

    # Implementation here
    ...
```

## Migration Guide

### From Old Code to New Libraries

#### Step 1: Identify Patterns
- Manual classes → attrs
- Try/except chains → glom
- Retry loops → @retry
- Manual caching → cachetools
- Custom batching → more-itertools

#### Step 2: Install Dependencies
```bash
pip install attrs boltons more-itertools retry deepdiff glom cachetools faker filelock anyio rich
```

#### Step 3: Refactor Incrementally
1. Start with data classes (attrs)
2. Add retry logic to flaky operations
3. Replace nested dict access with glom
4. Add caching to expensive functions
5. Refactor iteration with more-itertools
6. Add file locking where needed

#### Step 4: Test Thoroughly
- Run existing tests to ensure behavior unchanged
- Add new tests for edge cases
- Verify performance improvements
- Check memory usage with caching

## Resources

- [attrs Documentation](https://www.attrs.org/)
- [more-itertools Recipes](https://more-itertools.readthedocs.io/)
- [glom Tutorial](https://glom.readthedocs.io/)
- [cachetools Guide](https://cachetools.readthedocs.io/)
- [retry Documentation](https://pypi.org/project/retry/)
- [Faker Documentation](https://faker.readthedocs.io/)
- [Rich Documentation](https://rich.readthedocs.io/)

## Remember

**"The best automation code isn't clever. It's boring and hard to break."**

Write code that:
- Uses proven libraries instead of custom solutions
- Is obvious to read and maintain
- Handles failures automatically
- Types everything explicitly
- Tests with realistic data
- Locks critical sections
- Caches expensive operations
- Processes in sensible batches
