import time
import logging
from typing import Optional

import litellm
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
from groq import RateLimitError
from crewai import LLM

from app.config import settings

# Tell LiteLLM to retry on rate limits with exponential backoff.
litellm.num_retries = 5  # up to 5 retries per call
litellm.request_timeout = 120

logger = logging.getLogger(__name__)

_DEFAULT_MODEL = "llama-3.3-70b-versatile"
_MAX_RETRIES = 3
_BACKOFF_BASE = 2  # seconds; delay = base ** attempt


def _build_langchain_client(model: str) -> ChatGroq:
    return ChatGroq(
        model=model,
        api_key=settings.GROQ_API_KEY,
        temperature=0,
    )


def invoke_with_retry(
    prompt: str,
    model: str = _DEFAULT_MODEL,
    client: Optional[ChatGroq] = None,
) -> str:
    """Send a prompt to Groq with exponential-backoff retry on rate limits."""
    llm = client or _build_langchain_client(model)
    last_exc: Exception = RuntimeError("No attempts made")

    for attempt in range(_MAX_RETRIES):
        try:
            response = llm.invoke([HumanMessage(content=prompt)])
            return response.content
        except RateLimitError as exc:
            last_exc = exc
            wait = _BACKOFF_BASE ** attempt
            logger.warning("Groq rate limit hit (attempt %d/%d). Retrying in %ss.", attempt + 1, _MAX_RETRIES, wait)
            time.sleep(wait)
        except Exception as exc:
            logger.error("Groq call failed: %s", exc)
            raise

    raise last_exc


# LangChain singleton — used by invoke_with_retry() and direct LangChain callers.
groq_llm = _build_langchain_client(_DEFAULT_MODEL)

# CrewAI LLM instance — CrewAI uses LiteLLM internally, so we use its LLM wrapper.
# max_tokens caps response size to stay within Groq free-tier TPM limits across 5 sequential agents.
CREWAI_LLM = LLM(
    model=f"groq/{_DEFAULT_MODEL}",
    api_key=settings.GROQ_API_KEY,
    temperature=0,
    max_tokens=1500,
    timeout=120,
)


def test_connection() -> None:
    """Quick smoke-test. Run: python -m app.llm.groq_client"""
    reply = invoke_with_retry("Hello, are you working?")
    print(reply)


if __name__ == "__main__":
    test_connection()
