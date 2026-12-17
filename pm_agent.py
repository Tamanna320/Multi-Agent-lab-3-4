"""
Lab 3.4 -- pm_agent.py
======================
Implement a lightweight PM agent that analyses a user requirement and
produces a structured Spec for the Coder agent.

Spec schema
-----------
    goal:        str        -- one-sentence restatement of the task
    constraints: list[str]  -- specific requirements the code must satisfy
    filename:    str        -- always "word_counter.py" here

Do NOT change _get_client(), MODEL, or TARGET_FILE.
"""

import os

from openai import AsyncOpenAI
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv(override=True)

_OPENROUTER_BASE = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")

TARGET_FILE = "./project_files/word_counter.py"
_client: AsyncOpenAI | None = None
MODEL = "openai/gpt-5.4-mini"


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=_OPENROUTER_API_KEY,
            base_url=_OPENROUTER_BASE,
        )
    return _client


# TODO 1 -- Define the Spec Pydantic model
class Spec(BaseModel):
    """Structured engineering specification produced by the PM agent."""

    goal: str
    constraints: list[str]
    filename: str


PM_PROMPT = """You are a technical Product Manager analysing a software requirement.
Extract a clear engineering specification:
- `goal`: a concise one-sentence restatement of the task.
- `constraints`: a list of specific, testable behavioral requirements the code must satisfy.
- `filename`: set to "{filename}" (target file: {target_file}).

Requirement:
{requirement}
"""


# TODO 2 -- Implement run_pm_agent
async def run_pm_agent(requirement: str) -> Spec:
    """Analyse requirement, return Spec via structured LLM output.
    Use _get_client().beta.chat.completions.parse with response_format=Spec.
    Prompt must extract goal, constraints, and set filename=TARGET_FILE.
    """
    prompt = PM_PROMPT.format(
        requirement=requirement,
        filename=os.path.basename(TARGET_FILE),
        target_file=TARGET_FILE,
    )
    response = await _get_client().beta.chat.completions.parse(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format=Spec,
    )
    return response.choices[0].message.parsed
