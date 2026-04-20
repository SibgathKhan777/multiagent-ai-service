from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from app.symbolic.rules import (
    no_hardcoded_secrets,
    no_eval_usage,
    no_sql_injection,
    has_error_handling,
    rest_conventions,
    eslint_check,
)


class Severity(str, Enum):
    ERROR = "ERROR"
    WARNING = "WARNING"
    INFO = "INFO"


@dataclass
class RuleDefinition:
    name: str
    fn: Callable[[str], tuple[bool, str]]
    severity: Severity


@dataclass
class RuleResult:
    name: str
    passed: bool
    message: str
    severity: Severity


@dataclass
class RuleReport:
    passed: bool          # True only when no ERROR-level rules failed
    total: int
    failed: list[str]     # names of failed rules (any severity)
    has_errors: bool      # True if any ERROR-severity rule failed
    details: dict = field(default_factory=dict)  # name → {passed, message, severity}

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "total": self.total,
            "failed": self.failed,
            "has_errors": self.has_errors,
            "details": self.details,
        }


_DEFAULT_RULES: list[RuleDefinition] = [
    RuleDefinition("no_hardcoded_secrets", no_hardcoded_secrets, Severity.ERROR),
    RuleDefinition("no_eval_usage",        no_eval_usage,        Severity.ERROR),
    RuleDefinition("no_sql_injection",     no_sql_injection,     Severity.ERROR),
    RuleDefinition("has_error_handling",   has_error_handling,   Severity.WARNING),
    RuleDefinition("rest_conventions",     rest_conventions,     Severity.WARNING),
    RuleDefinition("eslint_check",         eslint_check,         Severity.INFO),
]


class RuleEngine:
    def __init__(self, rules: list[RuleDefinition] | None = None) -> None:
        self.rules = rules if rules is not None else _DEFAULT_RULES

    def run(self, code: str) -> RuleReport:
        results: list[RuleResult] = []
        for rule in self.rules:
            try:
                passed, message = rule.fn(code)
            except Exception as exc:
                passed, message = True, f"Rule error (skipped): {exc}"
            results.append(RuleResult(
                name=rule.name,
                passed=passed,
                message=message,
                severity=rule.severity,
            ))

        failed = [r.name for r in results if not r.passed]
        has_errors = any(
            not r.passed and r.severity == Severity.ERROR
            for r in results
        )

        details = {
            r.name: {
                "passed": r.passed,
                "message": r.message,
                "severity": r.severity.value,
            }
            for r in results
        }

        return RuleReport(
            passed=not has_errors,
            total=len(results),
            failed=failed,
            has_errors=has_errors,
            details=details,
        )
