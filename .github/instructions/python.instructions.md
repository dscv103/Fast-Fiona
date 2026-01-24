---
description: 'Python 3.13 development with modern automation libraries'
applyTo: '**/*.py'
---

# Python 3.13 Best Practices

## Mandatory Library Usage

### For Data Classes - Use attrs
```python
import attr

@attr.define
class User:
    id: int
    name: str
    email: str = attr.field(validator=attr.validators.matches_re(r"[^@]+@[^@]+"))
    active: bool = True
```

❌ Never write this:
```python
class User:
    def __init__(self, id, name, email, active=True):
        self.id = id
        self.name = name
        self.email = email
        self.active = active

    def __repr__(self):
        return f"User(id={self.id}, name={self.name})"
```

### For Retries - Use retry decorator
```python
from retry import retry

@retry(tries=3, delay=1, backoff=2)
def call_external_api(endpoint: str) -> dict:
    response = requests.get(endpoint)
    response.raise_for_status()
    return response.json()
```

❌ Never write this:
```python
def call_external_api(endpoint):
    for attempt in range(3):
        try:
            return requests.get(endpoint).json()
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1 * (2 ** attempt))
```

### For Nested Data - Use glom
```python
from glom import glom

# Extract deeply nested fields
user_email = glom(response, "data.users.0.profile.email")
all_ids = glom(data, ["items", ["id"]])
user_names = glom(data, ["users", ["profile.name"]], default=[])
```

❌ Never write this:
```python
try:
    user_email = response["data"]["users"][0]["profile"]["email"]
except (KeyError, IndexError, TypeError):
    user_email = None
```

### For Batch Processing - Use more-itertools
```python
from more_itertools import chunked, partition, windowed

# Process in batches
for batch in chunked(large_dataset, 100):
    db.bulk_insert(batch)

# Split by condition
valid, invalid = partition(lambda x: x.is_valid(), records)

# Sliding window
for window in windowed(data, 3):
    analyze_trend(window)
```

❌ Never write this:
```python
# Manual chunking
for i in range(0, len(data), 100):
    batch = data[i:i+100]
    process(batch)
```

### For Caching - Use cachetools
```python
from cachetools import cached, TTLCache
from cachetools.keys import hashkey

cache = TTLCache(maxsize=1000, ttl=600)

@cached(cache, key=lambda user_id: hashkey(user_id))
def get_user_profile(user_id: int) -> dict:
    return db.query_user(user_id)
```

❌ Never write this:
```python
_cache = {}

def get_user_profile(user_id):
    if user_id in _cache:
        return _cache[user_id]
    profile = db.query_user(user_id)
    _cache[user_id] = profile
    return profile
```

### For File Locking - Use filelock
```python
from filelock import FileLock, Timeout

lock = FileLock("app.lock")

try:
    with lock.acquire(timeout=10):
        # Critical section - only one process at a time
        update_shared_state()
except Timeout:
    logger.error("Another process is already running")
```

❌ Never write this:
```python
import os
import time

lock_file = "app.lock"
while os.path.exists(lock_file):
    time.sleep(0.1)
open(lock_file, 'w').close()
try:
    update_shared_state()
finally:
    os.remove(lock_file)
```

### For Test Data - Use faker
```python
from faker import Faker

fake = Faker()

def create_test_users(count: int) -> list[dict]:
    return [
        {
            "id": fake.uuid4(),
            "name": fake.name(),
            "email": fake.email(),
            "phone": fake.phone_number(),
            "address": fake.address(),
            "created_at": fake.date_time_this_year()
        }
        for _ in range(count)
    ]
```

❌ Never write this:
```python
def create_test_users(count):
    return [
        {
            "id": i,
            "name": f"User{i}",
            "email": f"user{i}@test.com",
            "phone": "555-1234",
        }
        for i in range(count)
    ]
```

### For Data Comparison - Use deepdiff
```python
from deepdiff import DeepDiff

old_config = load_config("v1")
new_config = load_config("v2")

diff = DeepDiff(old_config, new_config, ignore_order=True)
if diff:
    logger.warning(f"Configuration changes detected: {diff}")
```

❌ Never write this:
```python
if old_config != new_config:
    logger.warning("Configuration changed")  # What changed?
```

### For Utilities - Use boltons
```python
from boltons.dictutils import OMD
from boltons.iterutils import remap

# Ordered multidict
data = OMD()
data['key'] = 'value1'
data['key'] = 'value2'  # Both values retained

# Recursive dict operations
clean_data = remap(nested_dict, lambda p, k, v: v is not None)
```

### For Async Operations - Use anyio
```python
import anyio

async def fetch_multiple(urls: list[str]) -> list[dict]:
    """Fetch multiple URLs concurrently."""
    results = []

    async def fetch_one(url: str):
        response = await http_client.get(url)
        results.append(response.json())

    async with anyio.create_task_group() as tg:
        for url in urls:
            tg.start_soon(fetch_one, url)

    return results
```

### For Progress Display - Use rich
```python
from rich.progress import track, Progress
from rich.console import Console

console = Console()

# Simple progress
for item in track(items, description="Processing..."):
    process(item)

# Advanced progress
with Progress() as progress:
    task = progress.add_task("[cyan]Downloading...", total=len(files))
    for file in files:
        download(file)
        progress.update(task, advance=1)

console.print("[green]✓[/green] All tasks completed")
```

## Type Hints (Python 3.13 Native Syntax)

Always use Python 3.13 native type hint syntax:

```python
# Native generics (no imports needed)
def process_items(items: list[str]) -> dict[str, int]:
    return {item: len(item) for item in items}

# Union types with |
def parse_value(data: str | int | None) -> float | None:
    if data is None:
        return None
    return float(data)

# Type parameter defaults
class Container[T = str]:
    def __init__(self, value: T) -> None:
        self.value = value

    def get(self) -> T:
        return self.value

# Complex types
def batch_process(
    items: list[dict[str, Any]],
    handler: Callable[[dict], bool]
) -> tuple[list[dict], list[dict]]:
    """Process items and return successful and failed."""
    success: list[dict] = []
    failed: list[dict] = []
    for item in items:
        if handler(item):
            success.append(item)
        else:
            failed.append(item)
    return success, failed
```

## Complete Example: Data Processing Pipeline

```python
"""
Data processing pipeline with modern libraries.
"""
from __future__ import annotations

import attr
from retry import retry
from glom import glom
from cachetools import cached, TTLCache
from more_itertools import chunked
from filelock import FileLock
from faker import Faker
from deepdiff import DeepDiff
from rich.console import Console
from rich.progress import track
from typing import Any

# Configuration
@attr.define
class PipelineConfig:
    """Pipeline configuration."""
    source_url: str
    batch_size: int = 100
    max_retries: int = 3
    cache_ttl: int = 300
    output_path: str = "output.json"

# Setup
cache = TTLCache(maxsize=1000, ttl=300)
console = Console()
fake = Faker()

# Data fetching with retry
@retry(tries=3, delay=2, backoff=2)
def fetch_data(url: str) -> list[dict[str, Any]]:
    """Fetch data from API with automatic retry."""
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()

# Data extraction with glom
def extract_user_info(data: dict) -> dict[str, str | None]:
    """Extract nested user information safely."""
    return {
        "id": glom(data, "user.id", default=None),
        "email": glom(data, "user.profile.contact.email", default=None),
        "name": glom(data, "user.profile.name", default=None),
        "created": glom(data, "metadata.timestamps.created", default=None)
    }

# Cached computation
@cached(cache)
def compute_statistics(dataset_id: str) -> dict[str, float]:
    """Compute expensive statistics with caching."""
    data = load_dataset(dataset_id)
    return {
        "mean": sum(data) / len(data),
        "min": min(data),
        "max": max(data)
    }

# Batch processing
def process_records(records: list[dict]) -> list[dict]:
    """Process records in batches."""
    results = []
    for batch in track(
        list(chunked(records, 100)),
        description="Processing batches..."
    ):
        processed = [transform_record(r) for r in batch]
        results.extend(processed)
    return results

# Safe file writing
def save_results(data: dict, filepath: str) -> None:
    """Save results with file locking."""
    with FileLock(f"{filepath}.lock"):
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

# Configuration comparison
def validate_config_change(old: dict, new: dict) -> bool:
    """Validate configuration changes."""
    diff = DeepDiff(old, new, ignore_order=True)
    if diff:
        console.print(f"[yellow]Config changes:[/yellow] {diff}")
        return input("Approve changes? (y/n): ").lower() == 'y'
    return True

# Main pipeline
def run_pipeline(config: PipelineConfig) -> dict[str, Any]:
    """Execute the complete data pipeline."""
    console.print("[bold blue]Starting pipeline...[/bold blue]")

    # Fetch data with retry
    raw_data = fetch_data(config.source_url)
    console.print(f"[green]✓[/green] Fetched {len(raw_data)} records")

    # Extract information
    extracted = [extract_user_info(item) for item in raw_data]
    console.print(f"[green]✓[/green] Extracted user information")

    # Process in batches
    processed = process_records(extracted)
    console.print(f"[green]✓[/green] Processed {len(processed)} records")

    # Save with locking
    save_results({"records": processed}, config.output_path)
    console.print(f"[green]✓[/green] Saved to {config.output_path}")

    return {"success": True, "count": len(processed)}
```

## Testing Pattern

```python
"""Tests for data pipeline."""
import pytest
from faker import Faker

fake = Faker()

@pytest.fixture
def sample_user_data():
    """Generate realistic test data."""
    return {
        "user": {
            "id": fake.uuid4(),
            "profile": {
                "name": fake.name(),
                "contact": {
                    "email": fake.email(),
                    "phone": fake.phone_number()
                }
            }
        },
        "metadata": {
            "timestamps": {
                "created": fake.iso8601(),
                "updated": fake.iso8601()
            }
        }
    }

def test_extract_user_info(sample_user_data):
    """Test user information extraction."""
    result = extract_user_info(sample_user_data)

    assert result["id"] is not None
    assert "@" in result["email"]
    assert result["name"] is not None

def test_fetch_data_retry():
    """Test retry behavior on failure."""
    # Should retry automatically on failure
    result = fetch_data("https://api.example.com/data")
    assert isinstance(result, list)

def test_caching():
    """Test caching behavior."""
    # First call computes
    result1 = compute_statistics("test-dataset")
    # Second call uses cache
    result2 = compute_statistics("test-dataset")
    assert result1 == result2

@pytest.fixture
def test_records():
    """Generate test records."""
    return [
        {
            "id": fake.uuid4(),
            "value": fake.random_int(1, 100),
            "timestamp": fake.iso8601()
        }
        for _ in range(250)
    ]

def test_batch_processing(test_records):
    """Test batch processing."""
    results = process_records(test_records)
    assert len(results) == len(test_records)
```

## Error Handling Pattern

```python
from typing import TypedDict
from retry import retry

class Result(TypedDict):
    """Standardized result type."""
    success: bool
    data: dict | None
    error: str | None

@retry(tries=3, delay=2)
def safe_operation(param: str) -> Result:
    """Operation with standardized error handling."""
    try:
        data = perform_operation(param)
        return {
            "success": True,
            "data": data,
            "error": None
        }
    except ValueError as e:
        return {
            "success": False,
            "data": None,
            "error": f"Validation error: {str(e)}"
        }
    except Exception as e:
        logger.exception("Unexpected error")
        return {
            "success": False,
            "data": None,
            "error": f"System error: {str(e)}"
        }
```

## Validation Commands

Every Python file must pass:

```bash
# Type checking (strict mode)
mypy --strict --python-version 3.13 filename.py

# Linting
ruff check filename.py

# Formatting
black filename.py --check

# Testing
pytest tests/test_filename.py -v
```

## Quick Reference

| Task | Library | Pattern |
|------|---------|---------|
| Data class | attrs | `@attr.define` |
| Retry logic | retry | `@retry(tries=3, delay=2)` |
| Nested extraction | glom | `glom(data, "path.to.field")` |
| Caching | cachetools | `@cached(TTLCache(...))` |
| Batch processing | more-itertools | `chunked(items, 100)` |
| File locking | filelock | `with FileLock("file.lock"):` |
| Test data | faker | `fake.name()` |
| Comparison | deepdiff | `DeepDiff(old, new)` |
| Progress | rich | `track(items, description="...")` |

## Remember

Write code that is:
- **Obvious** - Use libraries, not clever tricks
- **Safe** - Retry automatically, lock properly
- **Fast** - Cache expensive operations
- **Tested** - Use realistic test data
- **Typed** - Type hint everything
