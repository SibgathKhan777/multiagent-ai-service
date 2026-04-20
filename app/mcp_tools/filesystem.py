import os
from pathlib import Path

_SANDBOX = (Path(__file__).parent.parent.parent / "generated_projects").resolve()


def _safe_path(relative: str) -> Path:
    target = (_SANDBOX / relative).resolve()
    if not str(target).startswith(str(_SANDBOX) + os.sep) and target != _SANDBOX:
        raise PermissionError(f"Path '{relative}' escapes sandbox")
    return target


def write_file(path: str, content: str) -> str:
    target = _safe_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Written {len(content)} bytes to {path}"


def read_file(path: str) -> str:
    target = _safe_path(path)
    if not target.exists():
        raise FileNotFoundError(f"File not found: {path}")
    return target.read_text(encoding="utf-8")


def list_directory(path: str = "") -> str:
    target = _safe_path(path) if path else _SANDBOX
    if not target.exists():
        return f"Directory '{path}' does not exist"
    if not target.is_dir():
        return f"'{path}' is not a directory"
    entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name))
    lines = []
    for entry in entries:
        marker = "/" if entry.is_dir() else ""
        lines.append(f"{'d' if entry.is_dir() else '-'}  {entry.name}{marker}")
    return "\n".join(lines) if lines else "(empty directory)"
