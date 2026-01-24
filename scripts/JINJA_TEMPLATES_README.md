# Spec-Driven Design with Jinja Templates

Complete toolkit for generating consistent specification documents using Jinja2 templates and structured data.

## 📦 What's Included

### Templates (`templates/`)
- `requirements_template.md.j2` - Requirements documents
- `api_contract_template.yaml.j2` - OpenAPI specifications
- `test_spec_template.md.j2` - Test specifications
- `task_breakdown_template.md.j2` - Task lists and user stories

### Example Data (`data/`)
- `requirements_data.yaml` - Example requirements
- `api_spec_data.yaml` - Example API specification

### Generator
- `generate_docs.py` - Python script to generate all documents

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install jinja2 pyyaml
```

### 2. Setup Project Structure

```bash
# Create directories
mkdir -p templates data docs

# Move templates
mv *_template.*.j2 templates/

# Move data files
mv *_data.yaml data/
# Rename to remove _data suffix
mv data/requirements_data.yaml data/requirements.yaml
mv data/api_spec_data.yaml data/api_spec.yaml
```

### 3. Generate Documents

```bash
python generate_docs.py
```

This creates:
- `docs/requirements.md`
- `docs/api_spec.yaml`
- `docs/test_spec.md`
- `docs/tasks.md`

## 📁 Recommended Project Structure

```
your-project/
├── .github/
│   ├── copilot-instructions.md          ← For CODE generation (keep existing)
│   ├── instructions/
│   │   └── python.instructions.md       ← For CODE (keep existing)
│   └── workflows/
│       └── generate-docs.yml            ← Auto-generate specs on data changes
├── templates/                            ← Jinja templates
│   ├── requirements_template.md.j2
│   ├── api_contract_template.yaml.j2
│   ├── test_spec_template.md.j2
│   └── task_breakdown_template.md.j2
├── data/                                 ← Structured source data (YAML/JSON)
│   ├── requirements.yaml
│   ├── api_spec.yaml
│   ├── test_spec.yaml
│   └── task_breakdown.yaml
├── docs/                                 ← Generated documentation
│   ├── requirements.md                  ← Auto-generated ✨
│   ├── api_spec.yaml                    ← Auto-generated ✨
│   ├── test_spec.md                     ← Auto-generated ✨
│   └── tasks.md                         ← Auto-generated ✨
├── scripts/
│   └── generate_docs.py                 ← Generation script
└── README.md
```

## 🎯 Use Cases

### 1. Requirements Documentation
- Define requirements in structured YAML
- Generate consistent requirement documents
- Track changes in version control
- Auto-update when requirements change

### 2. API Contracts
- Generate OpenAPI specs from data models
- Keep API docs synchronized with code
- Multi-format output (YAML, JSON, HTML)
- Validation with OpenAPI tools

### 3. Test Specifications
- Create comprehensive test documentation
- Link tests to requirements
- Generate test coverage matrices
- Track test execution status

### 4. Task Breakdown
- Convert user stories to tasks automatically
- Generate sprint planning documents
- Export to project management tools
- Maintain consistency across sprints

## 🔄 Workflow Integration

### Manual Generation

```bash
# Generate all documents
python generate_docs.py

# Or generate individual documents
python -c "
from generate_docs import generate_document
generate_document(
    'data/requirements.yaml',
    'requirements_template.md.j2',
    'docs/requirements.md'
)
"
```

### CI/CD Integration (GitHub Actions)

Create `.github/workflows/generate-docs.yml`:

```yaml
name: Generate Documentation
on:
  push:
    paths:
      - 'data/**.yaml'
      - 'templates/**.j2'

jobs:
  generate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.13'

      - name: Install dependencies
        run: |
          pip install jinja2 pyyaml

      - name: Generate documentation
        run: python generate_docs.py

      - name: Commit updated docs
        run: |
          git config user.name "Doc Bot"
          git config user.email "bot@example.com"
          git add docs/
          git diff --quiet && git diff --staged --quiet || \
            (git commit -m "Auto-update documentation [skip ci]" && git push)
```

### Pre-commit Hook

Create `.git/hooks/pre-commit`:

```bash
#!/bin/bash
# Regenerate docs before commit if data changed

if git diff --cached --name-only | grep -q "^data/.*\.yaml$"; then
    echo "📝 Regenerating documentation..."
    python generate_docs.py
    git add docs/
fi
```

## 🤖 AI Enhancement (Optional)

Combine Jinja templates with AI for best results:

### 1. AI Fills in Content
```python
# Use AI to generate descriptions
import openai

def ai_enhance_requirement(req_data):
    """Use AI to enhance requirement descriptions."""
    prompt = f"Expand this requirement: {req_data['title']}"
    response = openai.chat.completions.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}]
    )
    req_data['description'] = response.choices[0].message.content
    return req_data
```

### 2. AI Generates Acceptance Criteria
```python
def ai_generate_acceptance_criteria(requirement):
    """Generate acceptance criteria using AI."""
    prompt = f"""
    Generate 5 acceptance criteria for this requirement:
    Title: {requirement['title']}
    Description: {requirement['description']}
    """
    # AI generates criteria
    # Add to requirement['acceptance_criteria']
```

### 3. AI Suggests Test Cases
```python
def ai_suggest_tests(requirement):
    """AI suggests test cases for requirement."""
    # AI analyzes requirement
    # Generates test scenarios
    # Returns test case data for test_spec.yaml
```

## 💡 Best Practices

### 1. Keep Data in Version Control
- ✅ Store YAML/JSON data files in Git
- ✅ Track changes to requirements over time
- ✅ Use branches for different versions
- ✅ Code review data changes like code

### 2. Single Source of Truth
- ✅ Data files are the source of truth
- ✅ Generated docs are artifacts (can regenerate anytime)
- ✅ Don't manually edit generated docs
- ✅ Update data, regenerate docs

### 3. Validate Data
```python
# Add validation to generator script
import jsonschema

def validate_requirements(data):
    schema = {
        "type": "object",
        "properties": {
            "functional_requirements": {
                "type": "array",
                "items": {
                    "required": ["title", "description", "priority"]
                }
            }
        }
    }
    jsonschema.validate(data, schema)
```

### 4. Template Conventions
- Use `.j2` extension for Jinja templates
- Name templates descriptively: `{doctype}_template.{format}.j2`
- Add comments in templates for clarity
- Include generation timestamp in output

### 5. Collaboration
- ✅ Product managers edit YAML files
- ✅ Developers maintain templates
- ✅ Everyone reviews generated docs
- ✅ CI/CD ensures docs stay updated

## 📊 Example Data Schema

### Requirements (YAML)
```yaml
project:
  name: "Project Name"
  version: "1.0"

functional_requirements:
  - title: "Requirement Title"
    priority: "High|Medium|Low"
    status: "Planned|In Progress|Complete"
    description: "Detailed description"
    acceptance_criteria:
      - "Criterion 1"
      - "Criterion 2"
    dependencies:
      - "FR-001"
```

### API Spec (YAML)
```yaml
api:
  title: "API Name"
  version: "1.0.0"
  endpoints:
    - path: "/resource"
      method: "get|post|put|delete"
      summary: "Short description"
      parameters:
        - name: "param_name"
          type: "string|integer|boolean"
          required: true|false
```

## 🔧 Customization

### Add Custom Filters

In `generate_docs.py`:

```python
def setup_jinja_env(template_dir: str = "templates") -> Environment:
    env = Environment(loader=FileSystemLoader(template_dir))

    # Add custom filters
    env.filters['status_emoji'] = lambda s: {
        'Planned': '📋',
        'In Progress': '⚙️',
        'Complete': '✅'
    }.get(s, '❓')

    env.filters['priority_color'] = lambda p: {
        'High': 'red',
        'Medium': 'yellow',
        'Low': 'green'
    }.get(p, 'gray')

    return env
```

### Create New Templates

```bash
# Create new template
cp templates/requirements_template.md.j2 templates/my_custom_template.md.j2

# Edit template
vim templates/my_custom_template.md.j2

# Add to generator config
# Edit generate_docs.py and add to docs_to_generate list
```

## 🎓 Learning Resources

- [Jinja2 Documentation](https://jinja.palletsprojects.com/)
- [YAML Specification](https://yaml.org/spec/)
- [OpenAPI Specification](https://swagger.io/specification/)
- [Markdown Guide](https://www.markdownguide.org/)

## 📝 License

Use freely for your projects!

## 🤝 Contributing

1. Fork the repository
2. Create your feature branch
3. Add your template/example
4. Submit a pull request

---

## 🎯 Summary

### Why This Approach Works

✅ **Consistency**: Same format across all projects  
✅ **Automation**: Generate docs from data automatically  
✅ **Version Control**: Track changes like code  
✅ **Single Source**: Data is the source of truth  
✅ **Flexibility**: Easy to customize templates  
✅ **Integration**: Works with CI/CD pipelines  

### What You Get

- 4 production-ready templates
- Working generator script
- Example data files
- CI/CD integration examples
- Best practices guide

### Next Steps

1. ✅ Install dependencies: `pip install jinja2 pyyaml`
2. ✅ Run generator: `python generate_docs.py`
3. ✅ Review generated docs in `docs/`
4. ✅ Customize templates for your needs
5. ✅ Set up CI/CD automation
6. ✅ Start using for your projects!

**Remember**: Use Jinja for STRUCTURE (specs/docs), use AI instructions for CODE!
