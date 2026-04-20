import os
import logging

from langgraph.graph import StateGraph, END

from app.config import settings
from app.graph.state import PipelineState
from app.graph.nodes import (
    memory_search_node,
    architect_node,
    coder_node,
    reviewer_node,
    symbolic_validator_node,
    tester_node,
    integrator_node,
)
from app.graph.edges import should_retry_after_review, should_retry_after_symbolic

logger = logging.getLogger(__name__)

# LangSmith tracing — activated when LANGSMITH_API_KEY is present.
if settings.LANGSMITH_API_KEY and settings.LANGSMITH_API_KEY != "your_langsmith_api_key_here":
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.LANGSMITH_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = "multiagent-ai-service"
    logger.info("LangSmith tracing enabled (project: multiagent-ai-service)")
else:
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    logger.info("LangSmith tracing disabled (no LANGSMITH_API_KEY set)")


def _build_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    graph.add_node("memory_search",      memory_search_node)
    graph.add_node("architect",          architect_node)
    graph.add_node("coder",              coder_node)
    graph.add_node("reviewer",           reviewer_node)
    graph.add_node("symbolic_validator", symbolic_validator_node)
    graph.add_node("tester",             tester_node)
    graph.add_node("integrator",         integrator_node)

    graph.set_entry_point("memory_search")

    graph.add_edge("memory_search", "architect")
    graph.add_edge("architect", "coder")
    graph.add_edge("coder", "reviewer")

    # reviewer → coder (low score) or symbolic_validator (score OK)
    graph.add_conditional_edges(
        "reviewer",
        should_retry_after_review,
        {"coder": "coder", "symbolic_validator": "symbolic_validator"},
    )

    # symbolic_validator → coder (ERROR rules) or tester (clean)
    graph.add_conditional_edges(
        "symbolic_validator",
        should_retry_after_symbolic,
        {"coder": "coder", "tester": "tester"},
    )

    graph.add_edge("tester", "integrator")
    graph.add_edge("integrator", END)

    return graph


# Compiled graph — reused across requests.
_compiled_graph = _build_graph().compile()


def run_workflow(idea: str, task_id: str = "", callback_url: str = "") -> dict:
    """Run the full pipeline and return the structured final_output dict."""
    initial_state: PipelineState = {
        "idea": idea,
        "architecture": "",
        "code": "",
        "review_score": 0,
        "review_feedback": "",
        "tests": "",
        "symbolic_report": {},
        "similar_past_projects": [],
        "final_output": {},
        "retry_count": 0,
        "max_retries": 3,
        "task_id": task_id,
        "callback_url": callback_url,
    }

    logger.info("Starting workflow for idea: %s (task_id=%s)", idea[:80], task_id or "none")
    final_state = _compiled_graph.invoke(initial_state)
    logger.info(
        "Workflow complete. review_score=%s symbolic_passed=%s retries=%s",
        final_state.get("review_score"),
        final_state.get("symbolic_report", {}).get("passed"),
        final_state.get("retry_count"),
    )

    return final_state.get("final_output") or {
        "architecture": final_state.get("architecture", ""),
        "code": final_state.get("code", ""),
        "review_score": final_state.get("review_score", 0),
        "review_feedback": final_state.get("review_feedback", ""),
        "symbolic_report": final_state.get("symbolic_report", {}),
        "tests": final_state.get("tests", ""),
        "final_project": "",
    }
