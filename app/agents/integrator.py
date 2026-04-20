from crewai import Agent
from app.llm.groq_client import CREWAI_LLM
from app.mcp_tools.crewai_wrappers import filesystem_tools, shell_tools, github_tools


def get_integrator() -> Agent:
    return Agent(
        role="DevOps Engineer",
        goal="Merge all modules into a single, coherent, deployable project structure",
        backstory=(
            "You are a DevOps engineer who specializes in packaging applications for production. "
            "You wire together code, configuration, Dockerfiles, CI pipelines, and environment "
            "variables into a clean repository layout that any developer can clone and run "
            "immediately. You care deeply about reproducibility, secrets management, and "
            "zero-downtime deployments."
        ),
        llm=CREWAI_LLM,
        tools=[*filesystem_tools, *shell_tools, *github_tools],
        allow_delegation=False,
        verbose=True,
    )
