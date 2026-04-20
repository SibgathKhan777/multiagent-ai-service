import re
import time
import logging

import requests as http_requests
from crewai import Task, Crew, Process

from app.agents.architect import get_architect
from app.agents.coder import get_coder
from app.agents.reviewer import get_reviewer
from app.agents.tester import get_tester
from app.agents.integrator import get_integrator
from app.graph.state import PipelineState
from app.symbolic.engine import RuleEngine
from app.memory.vector_store import search_similar, store_generation

_rule_engine = RuleEngine()

logger = logging.getLogger(__name__)

_NODE_COOLDOWN = 65  # seconds between nodes — respects Groq free-tier 12k TPM window


# ── Progress notifications ────────────────────────────────────────────────────

def notify_progress(state: PipelineState, stage: str, data: dict = None) -> None:
    """Fire-and-forget POST to the Node.js callback URL with a progress stage update."""
    callback_url = state.get("callback_url", "")
    task_id = state.get("task_id", "")
    if not callback_url or not task_id:
        return
    try:
        http_requests.post(
            callback_url,
            json={"task_id": task_id, "stage": stage, "data": data or {}},
            timeout=3,
        )
    except Exception as exc:
        logger.debug("notify_progress failed (non-critical): %s", exc)


# ── Single-task runner ────────────────────────────────────────────────────────

def _run_single_task(agent, description: str, expected_output: str, cooldown: bool = True) -> str:
    """Execute a single-agent, single-task crew and return the raw output."""
    task = Task(description=description, expected_output=expected_output, agent=agent)
    crew = Crew(
        agents=[agent],
        tasks=[task],
        process=Process.sequential,
        verbose=True,
        memory=False,
    )
    result = crew.kickoff()
    output = result.tasks_output[0].raw if result.tasks_output else ""
    if cooldown:
        logger.info("Node complete. Cooling down %ss for Groq TPM window.", _NODE_COOLDOWN)
        time.sleep(_NODE_COOLDOWN)
    return output


# ── Context builder ───────────────────────────────────────────────────────────

def _build_past_context(similar: list[dict]) -> str:
    """Format search results into a concise context block for agent prompts."""
    if not similar:
        return ""
    lines = ["Here are similar past projects you can learn from:\n"]
    for i, item in enumerate(similar, 1):
        lines.append(
            f"{i}. Idea: {item['idea']}\n"
            f"   Similarity: {item['score']}\n"
            f"   Code snippet:\n{item['code_snippet'][:300]}\n"
        )
    return "\n".join(lines)


# ── LangGraph nodes ───────────────────────────────────────────────────────────

def memory_search_node(state: PipelineState) -> PipelineState:
    idea = state["idea"]
    logger.info("memory_search_node: searching for similar past projects")
    notify_progress(state, "memory_search", {"message": "Searching memory for similar projects…"})

    try:
        similar = search_similar(idea, top_k=3)
        logger.info("memory_search_node: found %d similar past projects", len(similar))
    except Exception as exc:
        logger.warning("memory_search_node: search failed (non-critical): %s", exc)
        similar = []

    return {**state, "similar_past_projects": similar}


def architect_node(state: PipelineState) -> PipelineState:
    idea = state["idea"]
    logger.info("architect_node: designing architecture for '%s'", idea[:60])
    notify_progress(state, "architect_start", {"message": "Designing architecture…"})

    past_context = _build_past_context(state.get("similar_past_projects", []))
    context_section = f"\n\n{past_context}" if past_context else ""

    output = _run_single_task(
        agent=get_architect(),
        description=(
            f"Design a clean, scalable software architecture for:\n\n{idea}"
            f"{context_section}\n\n"
            "Include tech stack, module breakdown, data flow, and API contracts. "
            "Be concise — under 800 words."
        ),
        expected_output="Architecture document under 800 words.",
    )
    notify_progress(state, "architect_done", {"message": "Architecture designed.", "preview": output[:200]})
    return {**state, "architecture": output}


def coder_node(state: PipelineState) -> PipelineState:
    retry_count = state.get("retry_count", 0)
    logger.info("coder_node: generating code (attempt %d)", retry_count + 1)
    notify_progress(state, "coder_start", {"message": f"Writing code (attempt {retry_count + 1})…", "attempt": retry_count + 1})

    feedback_section = ""
    if state.get("review_feedback"):
        feedback_section = (
            f"\n\nPrevious review feedback to address:\n{state['review_feedback']}"
        )

    past_context = _build_past_context(state.get("similar_past_projects", []))
    context_section = f"\n\n{past_context}" if past_context else ""

    output = _run_single_task(
        agent=get_coder(),
        description=(
            f"Architecture:\n{state['architecture']}"
            f"{context_section}\n\n"
            "Write production-quality Node.js/Express route handlers and service layer "
            f"based on the architecture above.{feedback_section} "
            "Keep the response under 800 words."
        ),
        expected_output="Node.js/Express source code under 800 words.",
    )
    notify_progress(state, "coder_done", {"message": "Code generated.", "codeLength": len(output)})
    return {**state, "code": output, "retry_count": retry_count + 1}


def reviewer_node(state: PipelineState) -> PipelineState:
    logger.info("reviewer_node: reviewing code")
    notify_progress(state, "reviewer_start", {"message": "Reviewing code quality…"})

    output = _run_single_task(
        agent=get_reviewer(),
        description=(
            f"Code to review:\n{state['code']}\n\n"
            "List issues by severity (critical / major / minor) with one-line fixes. "
            "End your response with exactly this line:\n"
            "SCORE: <integer 0-100>\n"
            "Keep the full response under 600 words."
        ),
        expected_output="Code review under 600 words ending with 'SCORE: <0-100>'.",
    )

    score = 0
    match = re.search(r"SCORE:\s*(\d+)", output, re.IGNORECASE)
    if match:
        score = min(100, max(0, int(match.group(1))))
    else:
        logger.warning("reviewer_node: no SCORE line found; defaulting to 0")

    feedback = re.sub(r"SCORE:\s*\d+", "", output, flags=re.IGNORECASE).strip()

    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 3)
    will_retry = score < 70 and retry_count < max_retries

    notify_progress(state, "reviewer_done", {
        "message": f"Review complete. Score: {score}/100.",
        "score": score,
        "willRetry": will_retry,
    })

    if will_retry:
        notify_progress(state, "retry", {
            "message": f"Score {score} < 70 — retrying code generation (attempt {retry_count + 1}/{max_retries}).",
            "score": score,
            "attempt": retry_count + 1,
        })

    return {**state, "review_score": score, "review_feedback": feedback}


def symbolic_validator_node(state: PipelineState) -> PipelineState:
    logger.info("symbolic_validator_node: running rule engine")
    notify_progress(state, "symbolic_start", {"message": "Running symbolic rule engine…"})

    report = _rule_engine.run(state.get("code", ""))
    report_dict = report.to_dict()

    status_msg = (
        f"Symbolic validation {'passed' if report.passed else 'FAILED'}. "
        f"{len(report.failed)}/{report.total} rules failed."
        + (f" ERROR rules: {[f for f in report.failed if report.details[f]['severity'] == 'ERROR']}" if report.has_errors else "")
    )
    logger.info("symbolic_validator_node: %s", status_msg)
    notify_progress(state, "symbolic_done", {
        "message": status_msg,
        "passed": report.passed,
        "hasErrors": report.has_errors,
        "failed": report.failed,
    })

    if report.has_errors:
        error_details = "\n".join(
            f"- [{d['severity']}] {name}: {d['message']}"
            for name, d in report.details.items()
            if not d["passed"]
        )
        combined_feedback = (
            state.get("review_feedback", "") +
            f"\n\nSymbolic validation errors (must fix):\n{error_details}"
        )
        return {**state, "symbolic_report": report_dict, "review_feedback": combined_feedback}

    return {**state, "symbolic_report": report_dict}


def tester_node(state: PipelineState) -> PipelineState:
    logger.info("tester_node: generating tests")
    notify_progress(state, "tester_start", {"message": "Generating test suite…"})

    output = _run_single_task(
        agent=get_tester(),
        description=(
            f"Code to test:\n{state['code']}\n\n"
            "Write a Jest + Supertest test suite covering the happy path and "
            "two edge cases per endpoint. Keep it under 600 words."
        ),
        expected_output="Jest + Supertest test file under 600 words.",
    )
    notify_progress(state, "tester_done", {"message": "Tests generated."})
    return {**state, "tests": output}


def integrator_node(state: PipelineState) -> PipelineState:
    logger.info("integrator_node: assembling final project")
    notify_progress(state, "integrator_start", {"message": "Assembling deployable project…"})

    output = _run_single_task(
        agent=get_integrator(),
        description=(
            f"Architecture:\n{state['architecture']}\n\n"
            f"Code:\n{state['code']}\n\n"
            f"Review feedback:\n{state['review_feedback']}\n\n"
            f"Tests:\n{state['tests']}\n\n"
            "Summarise how to combine these into a deployable project. "
            "List required files (Dockerfile, package.json, .env.example, README) "
            "with key content for each. Keep it under 600 words."
        ),
        expected_output="Deployment checklist under 600 words.",
        cooldown=False,
    )

    # Persist this successful generation to vector memory for future pipelines
    try:
        symbolic_report = state.get("symbolic_report", {})
        store_generation(
            idea=state["idea"],
            code=state.get("code", ""),
            metadata={
                "review_score": state.get("review_score", 0),
                "symbolic_passed": symbolic_report.get("passed", True),
                "architecture_snippet": state.get("architecture", "")[:500],
            },
        )
        logger.info("integrator_node: generation stored in vector memory")
    except Exception as exc:
        logger.warning("integrator_node: memory store failed (non-critical): %s", exc)

    final = {
        "architecture": state.get("architecture", ""),
        "code": state.get("code", ""),
        "review_score": state.get("review_score", 0),
        "review_feedback": state.get("review_feedback", ""),
        "symbolic_report": state.get("symbolic_report", {}),
        "tests": state.get("tests", ""),
        "final_project": output,
    }
    notify_progress(state, "integrator_done", {"message": "Pipeline complete!", "reviewScore": state.get("review_score", 0)})
    return {**state, "final_output": final}
