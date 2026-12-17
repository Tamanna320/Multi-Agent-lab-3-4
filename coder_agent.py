"""
Lab 3.4 -- coder_agent.py
=========================
Coder agent with:
- Configurable iteration limit via `QA_MAX_ITERATIONS` (default 5).
- Pre-QA self-reflection (`_self_reflect`) that critiques potential bugs/edge
  cases and produces a revised artifact BEFORE writing and submitting to QA.
- Iterative QA feedback revision loop via the A2A Broker.
"""

import os
import pathlib
from typing import Any

from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel

from a2a import Broker, Message

load_dotenv(override=True)

DEFAULT_MAX_ITERATIONS = 5


def get_max_iterations() -> int:
    """Return configured QA revision limit from QA_MAX_ITERATIONS (default 5)."""
    raw = os.getenv("QA_MAX_ITERATIONS", str(DEFAULT_MAX_ITERATIONS))
    value = int(raw)
    if value < 1:
        raise ValueError(f"QA_MAX_ITERATIONS must be >= 1, got {value}")
    return value


MAX_ITERATIONS = get_max_iterations()
FILENAME = "word_counter.py"
PROJECT_DIR = pathlib.Path(__file__).parent / "project_files"

_client: AsyncOpenAI | None = None
MODEL = "openai/gpt-5.4-mini"

_OPENROUTER_BASE = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")


class ReflectionResult(BaseModel):
    """Structured output for the pre-QA self-reflection critique and revision."""

    critique: str
    revised_code: str


def _get_client() -> AsyncOpenAI:
    """Lazy-initialised client -- avoids import-time errors in tests."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=_OPENROUTER_API_KEY,
            base_url=_OPENROUTER_BASE,
        )
    return _client


def _read_original_code(filename: str = FILENAME) -> str:
    return (PROJECT_DIR / filename).read_text(encoding="utf-8")


def _strip_code_fences(text: str) -> str:
    """Strip surrounding markdown code fences from LLM output if present."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()
    return stripped


def write_file(filename: str, code: str) -> None:
    """Write code to PROJECT_DIR / filename using Path.write_text."""
    PROJECT_DIR.mkdir(parents=True, exist_ok=True)
    (PROJECT_DIR / filename).write_text(code, encoding="utf-8")


async def _generate_initial_code(original_code: str) -> str:
    """Prompt the LLM to fix all bugs and return corrected Python code."""
    prompt = (
        "Fix all bugs in the following Python module so that every function "
        "matches its docstring and examples, handles edge cases cleanly, and "
        "has complete type annotations. Return ONLY valid Python source code "
        "with no markdown code fences or extra commentary.\n\n"
        f"{original_code}"
    )
    response = await _get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return _strip_code_fences(response.choices[0].message.content or "")


async def _self_reflect(
    code: str, filename: str = FILENAME
) -> tuple[str, str]:
    """Critique initial code for bugs/edge cases and produce a revised version before QA."""
    prompt = (
        f"Review your draft implementation of `{filename}` BEFORE sending it to QA.\n"
        "1. Write a concise `critique` identifying any potential bugs, edge cases "
        "(empty inputs, punctuation-only tokens, capitalization, sorting order, zero counts), "
        "or docstring mismatches.\n"
        "2. Provide `revised_code` containing the complete updated Python source code "
        "addressing every item in your critique (no markdown fences).\n\n"
        f"Draft code:\n{code}"
    )
    response = await _get_client().beta.chat.completions.parse(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        response_format=ReflectionResult,
    )
    parsed = response.choices[0].message.parsed
    return parsed.critique.strip(), _strip_code_fences(parsed.revised_code)


async def _apply_fixes(code: str, issues: list[dict[str, Any]]) -> str:
    """Prompt the LLM to fix specific QA issues and return updated Python code."""
    formatted_issues = "\n".join(
        f"Issue {idx} [{issue.get('severity', 'Unknown')}] "
        f"{issue.get('location', 'unknown')}: {issue.get('description', '')}"
        + (
            f" -> Fix: {issue['fix_instruction']}"
            if issue.get("fix_instruction")
            else ""
        )
        for idx, issue in enumerate(issues, start=1)
    )
    prompt = (
        "Update the following Python module to fix all of the QA issues listed "
        "below. Return ONLY the complete updated Python source code with no "
        "markdown code fences or extra commentary.\n\n"
        f"Issues to fix:\n{formatted_issues}\n\n"
        f"Current code:\n{code}"
    )
    response = await _get_client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    return _strip_code_fences(response.choices[0].message.content or "")


async def run_coder_agent(
    broker: Broker,
    server_script_path: str,
    *,
    filename: str = FILENAME,
    max_iterations: int | None = None,
    trace: list[str] | None = None,
) -> str:
    """A2A loop with pre-QA self-reflection and configurable revision limit."""
    limit = max_iterations if max_iterations is not None else get_max_iterations()
    code = _read_original_code(filename)
    issues: list[dict[str, Any]] = []

    for iteration in range(limit):
        print(f"[Coder] Iteration {iteration + 1}/{limit}: preparing code...")
        if iteration == 0:
            draft_code = await _generate_initial_code(code)
            if trace is not None:
                trace.append("generate")

            critique, code = await _self_reflect(draft_code, filename=filename)
            if trace is not None:
                trace.append("self_reflect")
            print(f"[Coder][Self-Reflection] Critique: {critique}")
        else:
            code = await _apply_fixes(code, issues)
            if trace is not None:
                trace.append("apply_fixes")

        write_file(filename, code)
        if trace is not None:
            trace.append("write")

        request = Message(
            sender="coder",
            receiver="qa",
            intent="review_request",
            payload={"filename": filename},
        )
        correlation_id = request.correlation_id
        print(f"[Coder] Sending review_request (correlation_id={correlation_id})")
        if trace is not None:
            trace.append("review_request")
        await broker.send(request)

        response = await broker.receive("coder")
        while response.correlation_id != correlation_id:
            response = await broker.receive("coder")

        if response.intent == "approved":
            if trace is not None:
                trace.append("approved")
            print(f"[Coder] Code approved by QA on iteration {iteration + 1}/{limit}!")
            return code

        if response.intent == "fix_instruction":
            issues = response.payload.get("issues", [])
            if response.payload.get("max_iterations_reached"):
                if trace is not None:
                    trace.append("unresolved_at_limit")
                print(
                    f"[Coder] Reached QA limit ({limit}) with {len(issues)} "
                    "unresolved issue(s)."
                )
                return code
            print(f"[Coder] Received {len(issues)} issue(s) from QA; revising...")

    print(f"[Coder] Terminated at iteration limit ({limit}) without approval.")
    return code
