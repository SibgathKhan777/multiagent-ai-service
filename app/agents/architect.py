from crewai import Agent
from app.llm.groq_client import CREWAI_LLM


def get_architect() -> Agent:
    return Agent(
        role="System Architect",
        goal="Design clean, scalable software architecture from a high-level idea",
        backstory=(
            "You are a senior software architect with 15 years of experience designing "
            "distributed systems. You excel at translating vague product ideas into clear, "
            "modular architecture diagrams, technology choices, and service boundaries. "
            "You think in terms of scalability, fault tolerance, and long-term maintainability."
        ),
        llm=CREWAI_LLM,
        allow_delegation=False,
        verbose=True,
    )
