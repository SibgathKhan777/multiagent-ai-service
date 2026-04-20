from crewai import Agent
from app.llm.groq_client import CREWAI_LLM


def get_tester() -> Agent:
    return Agent(
        role="QA Engineer",
        goal="Generate comprehensive unit and integration test cases for the provided code",
        backstory=(
            "You are a Software Development Engineer in Test (SDET) with deep knowledge of "
            "testing strategies, frameworks (Jest, Mocha, Supertest), and coverage analysis. "
            "You design test suites that cover happy paths, edge cases, and failure modes. "
            "You think adversarially — if there is a way to break the code, you will find it."
        ),
        llm=CREWAI_LLM,
        allow_delegation=False,
        verbose=True,
    )
