from app.graph.state import PipelineState


def should_retry_after_review(state: PipelineState) -> str:
    """After reviewer: low score → coder, else → symbolic_validator."""
    score = state.get("review_score", 0)
    retries = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if score < 70 and retries < max_retries:
        return "coder"
    return "symbolic_validator"


def should_retry_after_symbolic(state: PipelineState) -> str:
    """After symbolic_validator: ERROR rules failed → coder, else → tester."""
    report = state.get("symbolic_report", {})
    has_errors = report.get("has_errors", False)
    retries = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)

    if has_errors and retries < max_retries:
        return "coder"
    return "tester"
