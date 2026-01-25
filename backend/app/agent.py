"""
Pydantic AI Agent Definition.

This module would define the coding agent using Pydantic AI.
Since pydantic-ai is not a core dependency, this serves as documentation
for how the agent would be structured.

Example usage with pydantic-ai:
    from pydantic_ai import Agent, RunContext

    from backend.app.deps import CodingDependencies
    from backend.app.tools import fs, shell

    # Define the agent with Claude 3.5 Sonnet
    coder_agent = Agent(
        'anthropic:claude-3-5-sonnet-latest',
        deps_type=CodingDependencies,
        result_type=str,
        system_prompt='''You are an expert software engineer assistant.

You have access to filesystem and shell tools to help with coding tasks.
Always explain your reasoning before making changes.
When modifying files, provide clear descriptions of what and why.
Follow best practices and maintain code quality.

Available tools:
- read_file: Read file contents from the workspace
- write_file: Write content to a file in the workspace
- list_files: List files in a directory
- execute_shell: Run shell commands (with restrictions)

Security constraints:
- All file operations are sandboxed to the workspace root
- Shell commands are restricted to an allow-list
- Destructive commands require approval
- Network access is controlled

Always work safely and respect the sandbox boundaries.
'''
    )

    # Register filesystem tools
    @coder_agent.tool
    async def read_file(
        ctx: RunContext[CodingDependencies], file_path: str
    ) -> str:
        '''Read a file from the workspace.

        Args:
            file_path: Path relative to workspace root

        Returns:
            File contents as string
        '''
        return await fs.read_file(ctx.deps, file_path)

    @coder_agent.tool
    async def write_file(
        ctx: RunContext[CodingDependencies],
        file_path: str,
        content: str,
        reason: str
    ) -> str:
        '''Write content to a file in the workspace.

        Args:
            file_path: Path relative to workspace root
            content: Content to write
            reason: Explanation for this change

        Returns:
            Success message
        '''
        return await fs.write_file(ctx.deps, file_path, content, reason)

    @coder_agent.tool
    async def list_files(
        ctx: RunContext[CodingDependencies], directory: str = "."
    ) -> list[str]:
        '''List files in a directory.

        Args:
            directory: Directory path relative to workspace root

        Returns:
            List of relative file paths
        '''
        return await fs.list_files(ctx.deps, directory)

    @coder_agent.tool
    async def execute_shell(
        ctx: RunContext[CodingDependencies],
        command: str,
        timeout_sec: int = 900,
        cwd: str = ".",
    ) -> str:
        '''Execute a shell command in the workspace.

        Args:
            command: Shell command to execute
            timeout_sec: Timeout in seconds
            cwd: Working directory relative to workspace root

        Returns:
            Command output (stdout/stderr combined with exit code)
        '''
        result = await shell.execute_shell(
            ctx.deps, command, timeout_sec, cwd
        )

        if result.timed_out:
            return f"TIMEOUT: {result.stderr}"

        output_lines = []
        if result.stdout:
            output_lines.append("STDOUT:")
            output_lines.append(result.stdout)
        if result.stderr:
            output_lines.append("STDERR:")
            output_lines.append(result.stderr)
        output_lines.append(f"EXIT CODE: {result.exit_code}")

        return "\\n".join(output_lines)


    # Usage example:
    async def run_agent(prompt: str, workspace_root: Path) -> str:
        '''Run the coding agent with a prompt.'''
        deps = CodingDependencies(
            workspace_root=workspace_root,
            session_id="example-session"
        )

        result = await coder_agent.run(prompt, deps=deps)
        return result.data
"""

# Agent would be defined here when pydantic-ai is added as dependency
