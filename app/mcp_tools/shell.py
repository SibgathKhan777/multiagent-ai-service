import shlex
import shutil
import subprocess
from pathlib import Path

_ALLOWED_COMMANDS = {"npm", "node", "git", "ls", "cat"}
_TIMEOUT = 30
_SANDBOX = (Path(__file__).parent.parent.parent / "generated_projects").resolve()
_SANDBOX.mkdir(parents=True, exist_ok=True)

_DOCKER_IMAGE = "node:20-alpine"


def _docker_available() -> bool:
    if not shutil.which("docker"):
        return False
    try:
        result = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=5
        )
        return result.returncode == 0
    except Exception:
        return False


def run_command(cmd: str) -> str:
    try:
        parts = shlex.split(cmd)
    except ValueError as exc:
        return f"Error parsing command: {exc}"

    if not parts:
        return "Error: empty command"

    base = parts[0]
    if base not in _ALLOWED_COMMANDS:
        return (
            f"Error: '{base}' is not allowed. "
            f"Permitted commands: {', '.join(sorted(_ALLOWED_COMMANDS))}"
        )

    try:
        if _docker_available():
            docker_cmd = [
                "docker", "run", "--rm",
                "--network", "none",
                "--memory", "256m",
                "--cpus", "0.5",
                "-v", f"{_SANDBOX}:/workspace",
                "-w", "/workspace",
                _DOCKER_IMAGE,
                *parts,
            ]
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=_TIMEOUT,
            )
        else:
            proc = subprocess.run(
                parts,
                capture_output=True,
                text=True,
                timeout=_TIMEOUT,
                cwd=str(_SANDBOX),
            )
    except subprocess.TimeoutExpired:
        return f"Error: command timed out after {_TIMEOUT}s"
    except Exception as exc:
        return f"Error executing command: {exc}"

    out = proc.stdout.strip()
    err = proc.stderr.strip()
    if proc.returncode != 0:
        return f"Exit {proc.returncode}\nstdout: {out}\nstderr: {err}"
    return out if out else "(no output)"
