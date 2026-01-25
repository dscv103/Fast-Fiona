#!/usr/bin/env python3
"""
Documentation Generator Script

Generates specification documents from YAML data using Jinja2 templates.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import attr
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape
from retry import retry
from rich.console import Console
from rich.progress import track

# Configure console output
console = Console()


@attr.define
class DocumentSpec:
    """Specification for a document to generate."""

    name: str
    data: str
    template: str
    output: str


@attr.define
class DocumentGenerator:
    """Generate specification documents from YAML and Jinja2 templates."""

    template_dir: str = "templates"
    _env: Environment | None = attr.field(default=None, init=False, repr=False)

    @property
    def env(self) -> Environment:
        """Get or create Jinja2 environment."""
        if self._env is None:
            self._env = self._setup_jinja_env()
        return self._env

    def _setup_jinja_env(self) -> Environment:
        """Setup Jinja2 environment with custom filters."""
        env = Environment(
            loader=FileSystemLoader(self.template_dir),
            trim_blocks=True,
            lstrip_blocks=True,
            autoescape=select_autoescape(enabled_extensions=("html", "xml", "md", "j2")),
        )

        # Add custom filters
        env.filters["pascal_case"] = lambda s: "".join(
            word.capitalize() for word in str(s).split("_")
        )

        return env

    @retry(tries=3, delay=1, backoff=2)
    def load_yaml_data(self, filepath: str) -> dict[str, Any]:
        """
        Load data from YAML file with retry.

        Args:
            filepath: Path to YAML file

        Returns:
            Parsed YAML data

        Raises:
            FileNotFoundError: If file doesn't exist
            yaml.YAMLError: If YAML is invalid
        """
        with open(filepath) as f:
            return yaml.safe_load(f)

    @retry(tries=3, delay=1, backoff=2)
    def generate_document(self, spec: DocumentSpec) -> None:
        """
        Generate a document from data and template.

        Args:
            spec: Document specification

        Raises:
            FileNotFoundError: If data or template file not found
            jinja2.TemplateError: If template rendering fails
        """
        # Load data
        console.print(f"[cyan]📖 Loading data from {spec.data}...[/cyan]")
        data = self.load_yaml_data(spec.data)

        # Add generation metadata
        data["generation_date"] = datetime.now(tz=UTC).strftime("%Y-%m-%d %H:%M:%S")

        # Load template
        console.print(f"[cyan]📝 Loading template {spec.template}...[/cyan]")
        template = self.env.get_template(spec.template)

        # Render template
        console.print("[cyan]⚙️  Rendering document...[/cyan]")
        output = template.render(**data)

        # Write output
        output_path = Path(spec.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output)

        console.print(f"[green]✅ Generated: {spec.output}[/green]\n")

    def generate_all(self, specs: list[DocumentSpec]) -> dict[str, bool]:
        """
        Generate all specification documents.

        Args:
            specs: List of document specifications

        Returns:
            Dictionary mapping document names to success status
        """
        console.print("[bold blue]" + "=" * 70 + "[/bold blue]")
        console.print("[bold blue]Spec Document Generator[/bold blue]")
        console.print("[bold blue]" + "=" * 70 + "[/bold blue]\n")

        results: dict[str, bool] = {}

        for spec in track(specs, description="[cyan]Generating documents...[/cyan]"):
            console.print(f"\n[bold]Generating {spec.name}...[/bold]")
            console.print("-" * 70)

            try:
                self.generate_document(spec)
                results[spec.name] = True
            except FileNotFoundError as e:
                console.print(f"[yellow]⚠️  Skipping: {e}[/yellow]\n")
                results[spec.name] = False
            except Exception as e:
                console.print(f"[red]❌ Error: {e}[/red]\n")
                results[spec.name] = False

        console.print("\n[bold blue]" + "=" * 70 + "[/bold blue]")

        success_count = sum(results.values())
        total_count = len(results)

        if success_count == total_count:
            console.print("[bold green]✅ Document generation complete![/bold green]")
        else:
            console.print(
                f"[bold yellow]⚠️  Generated {success_count}/{total_count} documents[/bold yellow]"
            )

        console.print("[bold blue]" + "=" * 70 + "[/bold blue]")

        return results


def main() -> None:
    """Main entry point."""
    # Document specifications
    specs = [
        DocumentSpec(
            name="Requirements Document",
            data="data/requirements.yaml",
            template="requirements_template.md.j2",
            output="docs/requirements.md",
        ),
        DocumentSpec(
            name="API Contract",
            data="data/api_spec.yaml",
            template="api_contract_template.yaml.j2",
            output="docs/api_spec.yaml",
        ),
        DocumentSpec(
            name="Test Specification",
            data="data/test_spec.yaml",
            template="test_spec_template.md.j2",
            output="docs/test_spec.md",
        ),
        DocumentSpec(
            name="Task Breakdown",
            data="data/task_breakdown.yaml",
            template="task_breakdown_template.md.j2",
            output="docs/tasks.md",
        ),
    ]

    # Generate documents
    generator = DocumentGenerator()
    generator.generate_all(specs)


if __name__ == "__main__":
    main()
