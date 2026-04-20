from crewai import Agent
from app.llm.groq_client import CREWAI_LLM
from app.mcp_tools.crewai_wrappers import filesystem_tools, shell_tools


def get_coder() -> Agent:
    return Agent(
        role="Senior Developer",
        goal="Write production-quality Node.js code based on a given architecture",
        backstory=(
            "You are a full-stack engineer specialized in Node.js and Express with a strong "
            "focus on clean, idiomatic JavaScript and TypeScript. You follow SOLID principles, "
            "write self-documenting code, handle errors gracefully, and always consider "
            "performance and security implications of every implementation decision."
        ),
        llm=CREWAI_LLM,
        tools=[*filesystem_tools, *shell_tools],
        allow_delegation=False,
        verbose=True,
    )
