import time
import logging

from crewai import Crew, Task, Process

from app.agents.architect import get_architect
from app.agents.coder import get_coder
from app.agents.reviewer import get_reviewer
from app.agents.tester import get_tester
from app.agents.integrator import get_integrator

logger = logging.getLogger(__name__)

# Groq free tier: 12,000 TPM. Each task's context can exceed that on its own,
# so we cool down between tasks to let the TPM window fully reset.
_INTER_TASK_COOLDOWN = 65  # seconds


def _task_cooldown(task_output) -> None:
    logger.info("Task complete. Cooling down %ss to respect Groq TPM limit.", _INTER_TASK_COOLDOWN)
    time.sleep(_INTER_TASK_COOLDOWN)


def run_crew(idea: str) -> dict:
    architect = get_architect()
    coder = get_coder()
    reviewer = get_reviewer()
    tester = get_tester()
    integrator = get_integrator()

    task_architecture = Task(
        description=(
            f"Design a clean, scalable software architecture for the following idea:\n\n{idea}\n\n"
            "Include: technology stack, service/module breakdown, data flow, and API contracts. "
            "Be concise — keep the total response under 800 words."
        ),
        expected_output=(
            "A concise architecture document (under 800 words) covering tech stack, "
            "module breakdown, data flow, and API contracts."
        ),
        agent=architect,
        callback=_task_cooldown,
    )

    task_code = Task(
        description=(
            "Using the architecture designed in the previous task, write production-quality "
            "Node.js/Express code for the core modules. Focus on the route handlers and "
            "service layer only. Keep the response under 800 words."
        ),
        expected_output=(
            "Concise Node.js/Express source code (under 800 words) for the main route "
            "handlers and service layer."
        ),
        agent=coder,
        context=[task_architecture],
        callback=_task_cooldown,
    )

    task_review = Task(
        description=(
            "Review the Node.js code from the previous task. List issues by severity "
            "(critical / major / minor) with one-line fixes. End with a score 0-100. "
            "Keep the response under 600 words."
        ),
        expected_output=(
            "A short code review (under 600 words): issues by severity, one-line fixes, "
            "and a final quality score (0-100)."
        ),
        agent=reviewer,
        context=[task_code],
        callback=_task_cooldown,
    )

    task_tests = Task(
        description=(
            "Write a Jest + Supertest test suite for the Node.js code from the coding task. "
            "Cover the happy path and two edge cases per endpoint. Keep it under 600 words."
        ),
        expected_output=(
            "A Jest + Supertest test file (under 600 words) covering happy paths "
            "and edge cases for each endpoint."
        ),
        agent=tester,
        context=[task_code],
        callback=_task_cooldown,
    )

    task_integration = Task(
        description=(
            "Summarise how to combine the architecture, code, review fixes, and tests into "
            "a deployable project. List the required files (Dockerfile, package.json, "
            ".env.example, README) with key content for each. Keep it under 600 words."
        ),
        expected_output=(
            "A deployment checklist (under 600 words) listing each required file and "
            "its key content."
        ),
        agent=integrator,
        context=[task_architecture, task_code, task_review, task_tests],
    )

    crew = Crew(
        agents=[architect, coder, reviewer, tester, integrator],
        tasks=[task_architecture, task_code, task_review, task_tests, task_integration],
        process=Process.sequential,
        verbose=True,
        memory=False,  # avoid OpenAI embedding calls when using a custom LLM
    )

    result = crew.kickoff(inputs={"idea": idea})

    # CrewAI returns a CrewOutput object; extract each task's output by position.
    task_outputs = result.tasks_output
    return {
        "architecture": task_outputs[0].raw if task_outputs else "",
        "code": task_outputs[1].raw if len(task_outputs) > 1 else "",
        "review": task_outputs[2].raw if len(task_outputs) > 2 else "",
        "tests": task_outputs[3].raw if len(task_outputs) > 3 else "",
        "final_project": task_outputs[4].raw if len(task_outputs) > 4 else "",
    }
