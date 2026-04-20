from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.symbolic.engine import RuleEngine

router = APIRouter(prefix="/validate", tags=["validate"])

_engine = RuleEngine()


class ValidateRequest(BaseModel):
    code: str


class RuleDetail(BaseModel):
    passed: bool
    message: str
    severity: str


class ValidateResponse(BaseModel):
    passed: bool
    total: int
    failed: list[str]
    has_errors: bool
    details: dict[str, RuleDetail]


@router.post("/code", response_model=ValidateResponse)
def validate_code(body: ValidateRequest):
    if not body.code.strip():
        raise HTTPException(status_code=422, detail="'code' must not be empty.")
    report = _engine.run(body.code)
    return ValidateResponse(
        passed=report.passed,
        total=report.total,
        failed=report.failed,
        has_errors=report.has_errors,
        details={
            name: RuleDetail(**detail)
            for name, detail in report.details.items()
        },
    )
