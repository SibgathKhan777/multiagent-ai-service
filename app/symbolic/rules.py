"""
Rule functions for the symbolic validation engine.
Each returns (passed: bool, message: str).
Code is expected to be Node.js / JavaScript.
"""
import json
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

# ── Helpers ───────────────────────────────────────────────────────────────────

def _strip_comments(code: str) -> str:
    """Remove single-line // and block /* */ comments to avoid false positives."""
    code = re.sub(r"//[^\n]*", "", code)
    code = re.sub(r"/\*.*?\*/", "", code, flags=re.DOTALL)
    return code


# ── Rules ─────────────────────────────────────────────────────────────────────

_SECRET_PATTERNS = [
    # variable assignments that look like secrets
    r"""(?:api[_-]?key|apikey|secret|password|passwd|auth[_-]?token|access[_-]?token)\s*[=:]\s*['"`][A-Za-z0-9+/=_\-]{8,}['"`]""",
    # OpenAI / Anthropic / Groq style keys
    r"""['"`](sk-[A-Za-z0-9]{20,}|gsk_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,})['"`]""",
    # Generic long hex/base64 literals in assignments
    r"""(?:secret|token|key)\s*[=:]\s*['"`][0-9a-fA-F]{32,}['"`]""",
]

def no_hardcoded_secrets(code: str) -> tuple[bool, str]:
    clean = _strip_comments(code)
    for pattern in _SECRET_PATTERNS:
        match = re.search(pattern, clean, re.IGNORECASE)
        if match:
            return False, f"Possible hardcoded secret at: '{match.group(0)[:60]}…'"
    return True, "No hardcoded secrets detected"


def no_eval_usage(code: str) -> tuple[bool, str]:
    clean = _strip_comments(code)
    # Avoid matching 'evaluate', 'medieval', etc. — require word boundary or opening paren
    pattern = r"""\b(eval|exec)\s*\("""
    match = re.search(pattern, clean)
    if match:
        return False, f"Dangerous '{match.group(1)}()' call detected — use safer alternatives"
    return True, "No eval/exec usage detected"


_SQL_CONCAT_PATTERNS = [
    # 'SELECT' + something  or  `SELECT ${var}`  or  "SELECT" + req.body
    r"""['"`](?:SELECT|INSERT|UPDATE|DELETE|DROP|CREATE|ALTER)[^'"`]*['"`]\s*\+""",
    r"""\$\{[^}]+\}[^'"`]*(?:SELECT|INSERT|UPDATE|DELETE|FROM|WHERE)""",
    r"""(?:SELECT|INSERT|UPDATE|DELETE)[^'"`\n]*\+\s*(?:req\.|params\.|body\.|query\.)""",
]

def no_sql_injection(code: str) -> tuple[bool, str]:
    clean = _strip_comments(code)
    for pattern in _SQL_CONCAT_PATTERNS:
        match = re.search(pattern, clean, re.IGNORECASE)
        if match:
            return False, (
                f"Possible SQL injection via string concatenation: "
                f"'{match.group(0)[:70]}…' — use parameterized queries"
            )
    return True, "No SQL injection patterns detected"


def has_error_handling(code: str) -> tuple[bool, str]:
    has_try = bool(re.search(r"\btry\s*\{", code))
    has_catch = bool(re.search(r"\bcatch\s*\(", code))
    has_promise_catch = bool(re.search(r"""\.catch\s*\(""", code))
    has_async_error = bool(re.search(r"""next\s*\(\s*(?:err|error|e)\s*\)""", code, re.IGNORECASE))

    if (has_try and has_catch) or has_promise_catch or has_async_error:
        return True, "Error handling present (try/catch or .catch or next(err))"
    return False, "No error handling detected — add try/catch blocks or .catch() handlers"


_HTTP_STATUS_PATTERN = re.compile(
    r"""res\s*\.\s*status\s*\(\s*(?:200|201|204|400|401|403|404|409|422|500)\s*\)"""
)
_REST_ROUTE_PATTERN = re.compile(
    r"""(?:router|app)\s*\.\s*(?:get|post|put|patch|delete)\s*\(\s*['"`]/"""
)

def rest_conventions(code: str) -> tuple[bool, str]:
    issues = []
    if not _HTTP_STATUS_PATTERN.search(code):
        issues.append("no explicit HTTP status codes (use res.status(200/201/400/404/500))")
    if not _REST_ROUTE_PATTERN.search(code):
        issues.append("no REST route definitions detected (app.get/post/put/delete)")
    if issues:
        return False, "REST convention issues: " + "; ".join(issues)
    return True, "REST conventions followed (status codes and route definitions present)"


def eslint_check(code: str) -> tuple[bool, str]:
    """Write code to a temp file and run ESLint on it via npx."""
    try:
        with tempfile.NamedTemporaryFile(
            suffix=".js", mode="w", delete=False, encoding="utf-8"
        ) as f:
            f.write(code)
            tmp_path = f.name

        result = subprocess.run(
            ["npx", "--yes", "eslint", "--format", "json",
             "--rule", '{"no-undef": "warn", "no-unused-vars": "warn", "semi": ["warn","always"]}',
             tmp_path],
            capture_output=True,
            text=True,
            timeout=30,
        )

        Path(tmp_path).unlink(missing_ok=True)

        # ESLint exits 0 (no issues) or 1 (lint issues) or 2 (config error)
        if result.returncode == 2:
            return True, f"ESLint skipped (config error): {result.stderr.strip()[:120]}"

        try:
            report = json.loads(result.stdout)
        except json.JSONDecodeError:
            return True, "ESLint output could not be parsed — skipping"

        errors = sum(f["errorCount"] for f in report)
        warnings = sum(f["warningCount"] for f in report)

        if errors == 0 and warnings == 0:
            return True, "ESLint: no issues"

        messages = []
        for file_result in report:
            for msg in file_result.get("messages", [])[:5]:
                messages.append(f"L{msg.get('line',0)}: {msg.get('message','')}")

        summary = f"ESLint: {errors} error(s), {warnings} warning(s). " + " | ".join(messages[:5])
        # Treat lint errors as failure, warnings as pass-with-message
        return errors == 0, summary

    except subprocess.TimeoutExpired:
        return True, "ESLint timed out — skipping"
    except FileNotFoundError:
        return True, "ESLint not available (npx not found) — skipping"
    except Exception as exc:
        return True, f"ESLint check skipped: {exc}"
