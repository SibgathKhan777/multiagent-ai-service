from pydantic import BaseModel, Field
from crewai.tools import BaseTool

from app.mcp_tools import filesystem, shell, github


# ── Filesystem tools ──────────────────────────────────────────────────────────

class _WriteFileInput(BaseModel):
    path: str = Field(description="Relative file path inside generated_projects/")
    content: str = Field(description="Text content to write")


class WriteFileTool(BaseTool):
    name: str = "Write File"
    description: str = (
        "Write text content to a file inside the generated_projects sandbox. "
        "Parent directories are created automatically. "
        "Input: path (relative), content (text)."
    )
    args_schema: type[BaseModel] = _WriteFileInput

    def _run(self, path: str, content: str) -> str:
        return filesystem.write_file(path, content)


class _ReadFileInput(BaseModel):
    path: str = Field(description="Relative file path inside generated_projects/")


class ReadFileTool(BaseTool):
    name: str = "Read File"
    description: str = (
        "Read and return the text content of a file from the generated_projects sandbox."
    )
    args_schema: type[BaseModel] = _ReadFileInput

    def _run(self, path: str) -> str:
        return filesystem.read_file(path)


class _ListDirInput(BaseModel):
    path: str = Field(default="", description="Relative directory path (empty = root of sandbox)")


class ListDirectoryTool(BaseTool):
    name: str = "List Directory"
    description: str = (
        "List files and folders in a directory inside the generated_projects sandbox."
    )
    args_schema: type[BaseModel] = _ListDirInput

    def _run(self, path: str = "") -> str:
        return filesystem.list_directory(path)


# ── Shell tool ────────────────────────────────────────────────────────────────

class _RunCommandInput(BaseModel):
    cmd: str = Field(
        description=(
            "Shell command to execute. Allowed prefixes: npm, node, git, ls, cat. "
            "Runs in generated_projects/ directory with a 30-second timeout."
        )
    )


class RunCommandTool(BaseTool):
    name: str = "Run Command"
    description: str = (
        "Execute a whitelisted shell command (npm, node, git, ls, cat) inside the "
        "generated_projects sandbox. Returns stdout/stderr and exit code."
    )
    args_schema: type[BaseModel] = _RunCommandInput

    def _run(self, cmd: str) -> str:
        return shell.run_command(cmd)


# ── GitHub tools ──────────────────────────────────────────────────────────────

class _CreateRepoInput(BaseModel):
    name: str = Field(description="Repository name (no spaces)")
    description: str = Field(default="", description="Short repository description")


class CreateRepoTool(BaseTool):
    name: str = "Create GitHub Repo"
    description: str = (
        "Create a new public GitHub repository under the authenticated user. "
        "Requires GITHUB_TOKEN in environment."
    )
    args_schema: type[BaseModel] = _CreateRepoInput

    def _run(self, name: str, description: str = "") -> str:
        return github.create_repo(name, description)


class _PushCodeInput(BaseModel):
    repo_name: str = Field(description="Repository name (must already exist)")
    files_dict: dict[str, str] = Field(
        description="Mapping of relative file paths to their text content"
    )


class PushCodeTool(BaseTool):
    name: str = "Push Code to GitHub"
    description: str = (
        "Push one or more files to an existing GitHub repository's default branch. "
        "files_dict maps relative paths to file content strings."
    )
    args_schema: type[BaseModel] = _PushCodeInput

    def _run(self, repo_name: str, files_dict: dict[str, str]) -> str:
        return github.push_code(repo_name, files_dict)


# ── Singleton instances ───────────────────────────────────────────────────────

write_file_tool = WriteFileTool()
read_file_tool = ReadFileTool()
list_directory_tool = ListDirectoryTool()
run_command_tool = RunCommandTool()
create_repo_tool = CreateRepoTool()
push_code_tool = PushCodeTool()

filesystem_tools = [write_file_tool, read_file_tool, list_directory_tool]
shell_tools = [run_command_tool]
github_tools = [create_repo_tool, push_code_tool]
