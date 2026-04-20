import base64
from typing import Optional

from github import Github, GithubException

from app.config import settings


def _client() -> Github:
    token = settings.GITHUB_TOKEN
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set in .env")
    return Github(token)


def create_repo(name: str, description: str = "") -> str:
    gh = _client()
    user = gh.get_user()
    try:
        repo = user.create_repo(
            name=name,
            description=description,
            private=False,
            auto_init=True,
        )
        return f"Created repository: {repo.full_name} — {repo.html_url}"
    except GithubException as exc:
        if exc.status == 422:
            return f"Repository '{name}' already exists under {user.login}"
        raise


def push_code(repo_name: str, files_dict: dict[str, str]) -> str:
    """
    Push files to the default branch of an existing repo.

    files_dict: {relative_path: file_content}
    """
    gh = _client()
    user = gh.get_user()
    full_name = f"{user.login}/{repo_name}"

    try:
        repo = gh.get_repo(full_name)
    except GithubException:
        return f"Repository '{full_name}' not found. Create it first with create_repo."

    branch = repo.default_branch
    pushed = []
    errors = []

    for path, content in files_dict.items():
        encoded = base64.b64encode(content.encode()).decode()
        message = f"Add {path}"
        try:
            try:
                existing = repo.get_contents(path, ref=branch)
                repo.update_file(path, message, content, existing.sha, branch=branch)
            except GithubException:
                repo.create_file(path, message, content, branch=branch)
            pushed.append(path)
        except GithubException as exc:
            errors.append(f"{path}: {exc.data.get('message', str(exc))}")

    summary = f"Pushed {len(pushed)} file(s) to {full_name}/{branch}."
    if errors:
        summary += f"\nErrors ({len(errors)}): " + "; ".join(errors)
    return summary
