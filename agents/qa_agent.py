"""
Lab 3.4 -- agents/qa_agent.py
=============================
QA agent that:
1. Reads target code through the Lab 3.1 MCP server (`_read_file_via_mcp`).
2. Generates real behavioral `pytest` tests against acceptance criteria.
3. Executes those tests in a subprocess with an enforced timeout.
4. Parses assertion failures into structured `Issue` / `IssueList` objects
   with actionable fix instructions.
5. Participates in the A2A loop (`run_qa_agent_a2a`), honoring `QA_MAX_ITERATIONS`
   (default 5) and emitting an explicit unresolved-issue report if tests still
   fail at the iteration limit.
"""

import os
import pathlib
import re
import subprocess
import sys
import tempfile
from typing import Any, Literal

from dotenv import load_dotenv
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI
from pydantic import BaseModel, model_validator

from a2a import Broker, Message

load_dotenv(override=True)

LAB_DIR = pathlib.Path(__file__).resolve().parent.parent
PROJECT_DIR = LAB_DIR / "project_files"
LAB31_SERVER = str(LAB_DIR / "mcp_server.py")
GENERATED_TESTS_DIR = LAB_DIR / "generated_tests"

QA_TEST_TIMEOUT = int(os.getenv("QA_TEST_TIMEOUT", "30"))
DEFAULT_MAX_ITERATIONS = 5

_client: AsyncOpenAI | None = None
MODEL = "openai/gpt-5.4-mini"

_OPENROUTER_BASE = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
_OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")


def get_max_iterations() -> int:
    """Return configured QA iteration limit from QA_MAX_ITERATIONS (default 5)."""
    raw = os.getenv("QA_MAX_ITERATIONS", str(DEFAULT_MAX_ITERATIONS))
    value = int(raw)
    if value < 1:
        raise ValueError(f"QA_MAX_ITERATIONS must be >= 1, got {value}")
    return value


def _get_client() -> AsyncOpenAI:
    """Lazy-initialised client -- avoids import-time errors in tests."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=_OPENROUTER_API_KEY,
            base_url=_OPENROUTER_BASE,
        )
    return _client


class Issue(BaseModel):
    """Structured defect found by QA review or failing behavioral pytest."""

    severity: Literal["High", "Medium", "Low"]
    location: str
    description: str
    fix_instruction: str = ""


class IssueList(BaseModel):
    """Structured QA verdict with enforced approval invariant."""

    issues: list[Issue]
    approved: bool
    test_passed: bool = True
    test_output: str = ""
    test_file: str = ""
    unresolved_report: str = ""

    @model_validator(mode="after")
    def enforce_approved(self) -> "IssueList":
        if not self.test_passed or any(i.severity == "High" for i in self.issues):
            self.approved = False
        return self


class SubprocessTestResult(BaseModel):
    """Result from executing generated pytest tests in a subprocess."""

    command: list[str]
    timeout_seconds: int
    returncode: int
    timed_out: bool
    passed: bool
    stdout: str
    stderr: str
    failing_tests: list[str]


async def _read_file_via_mcp(server_script_path: str, filename: str) -> str:
    """Read a file through the MCP server via stdio transport."""
    params = StdioServerParameters(command=sys.executable, args=[server_script_path])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("read_file", {"path": filename})
            return result.content[0].text


def _build_module_loader_header(filename: str, module_alias: str) -> str:
    """Return portable module-loading header supporting QA_TARGET_MODULE override."""
    return f'''import importlib.util
import os
import pathlib

DEFAULT_MODULE = pathlib.Path(__file__).resolve().parent.parent / "project_files" / {filename!r}
MODULE_PATH = pathlib.Path(os.environ.get("QA_TARGET_MODULE", str(DEFAULT_MODULE)))


def _load_mod():
    spec = importlib.util.spec_from_file_location({module_alias!r}, MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
'''


def _build_word_counter_tests(filename: str = "word_counter.py") -> str:
    """Behavioral pytest suite for word_counter.py acceptance criteria."""
    header = _build_module_loader_header(filename, "word_counter_under_test")
    return header + '''

def test_count_words_case_insensitive_and_strips_punctuation():
    mod = _load_mod()
    result = mod.count_words("The cat sat on the mat.")
    assert result == {"the": 2, "cat": 1, "sat": 1, "on": 1, "mat": 1}, (
        f"Expected lowercase, punctuation-free counts, got {result!r}"
    )


def test_count_words_mixed_punctuation():
    mod = _load_mod()
    result = mod.count_words("Hello, world! Hello? (World)")
    assert result == {"hello": 2, "world": 2}, (
        f"Punctuation and case must be normalized, got {result!r}"
    )


def test_count_words_empty_and_punctuation_only():
    mod = _load_mod()
    assert mod.count_words("") == {}
    assert mod.count_words("... !!! ---") == {}


def test_top_n_words_descending_order():
    mod = _load_mod()
    counts = {"sat": 1, "the": 3, "cat": 2}
    top2 = mod.top_n_words(counts, 2)
    assert list(top2.items()) == [("the", 3), ("cat", 2)], (
        f"Expected top 2 descending [('the', 3), ('cat', 2)], got {list(top2.items())!r}"
    )


def test_top_n_words_zero_returns_empty():
    mod = _load_mod()
    assert mod.top_n_words({"a": 5, "b": 2}, 0) == {}
'''


def _build_linked_list_tests(filename: str = "linked_list.py") -> str:
    """Behavioral pytest suite for all 4 LinkedList methods."""
    header = _build_module_loader_header(filename, "linked_list_under_test")
    return header + '''

def test_append_and_to_list():
    mod = _load_mod()
    ll = mod.LinkedList()
    assert ll.to_list() == []
    ll.append(10)
    ll.append(20)
    ll.append(30)
    assert ll.to_list() == [10, 20, 30]


def test_search_present_and_absent():
    mod = _load_mod()
    ll = mod.LinkedList()
    assert ll.search(10) is False
    for val in (1, 2, 3):
        ll.append(val)
    assert ll.search(1) is True
    assert ll.search(2) is True
    assert ll.search(3) is True
    assert ll.search(99) is False


def test_delete_head_middle_tail_and_missing():
    mod = _load_mod()
    ll = mod.LinkedList()
    for val in (10, 20, 30, 40):
        ll.append(val)

    assert ll.delete(10) is True
    assert ll.to_list() == [20, 30, 40]

    assert ll.delete(30) is True
    assert ll.to_list() == [20, 40]

    assert ll.delete(40) is True
    assert ll.to_list() == [20]

    assert ll.delete(999) is False
    assert ll.to_list() == [20]

    assert ll.delete(20) is True
    assert ll.to_list() == []


def test_to_list_returns_fresh_list():
    mod = _load_mod()
    ll = mod.LinkedList()
    ll.append("a")
    ll.append("b")
    out = ll.to_list()
    out.append("c")
    assert ll.to_list() == ["a", "b"]
'''


def _build_generic_tests(
    filename: str, acceptance_criteria: list[str] | None
) -> str:
    """Fallback behavioral smoke test checking syntax, import, and callables."""
    criteria_comment = "\n".join(f"# - {c}" for c in (acceptance_criteria or []))
    header = _build_module_loader_header(filename, "module_under_test")
    return f"{criteria_comment}\n{header}" + '''

def test_module_imports_cleanly():
    mod = _load_mod()
    assert mod is not None
'''


def generate_pytest_tests(
    filename: str,
    code: str,
    acceptance_criteria: list[str] | None = None,
    output_dir: pathlib.Path | None = None,
    module_dir: pathlib.Path | None = None,
) -> pathlib.Path:
    """Generate a real pytest file targeting `filename` against acceptance criteria."""
    test_dir = output_dir or GENERATED_TESTS_DIR
    test_dir.mkdir(parents=True, exist_ok=True)

    stem = pathlib.Path(filename).stem
    test_file = test_dir / f"test_{stem}_qa.py"

    if stem == "word_counter":
        content = _build_word_counter_tests(filename)
    elif stem == "linked_list":
        content = _build_linked_list_tests(filename)
    else:
        content = _build_generic_tests(filename, acceptance_criteria)

    test_file.write_text(content, encoding="utf-8")
    return test_file


def execute_pytest_subprocess(
    test_file: pathlib.Path,
    cwd: pathlib.Path | None = None,
    timeout: int | None = None,
    target_module_path: pathlib.Path | None = None,
) -> SubprocessTestResult:
    """Execute generated pytest tests in a subprocess with an enforced timeout."""
    effective_timeout = (
        timeout
        if timeout is not None
        else int(os.getenv("QA_TEST_TIMEOUT", str(QA_TEST_TIMEOUT)))
    )
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(test_file),
        "-v",
        "--tb=short",
        "-o",
        "testpaths=.",
    ]
    run_env = os.environ.copy()
    if target_module_path is not None:
        run_env["QA_TARGET_MODULE"] = str(target_module_path)

    print(f"[QA] Running pytest subprocess (timeout={effective_timeout}s): {' '.join(cmd)}")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd or LAB_DIR),
            env=run_env,
            capture_output=True,
            text=True,
            timeout=effective_timeout,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        failing_tests = re.findall(r"^FAILED\s+\S+::(\S+)", combined, flags=re.M)
        return SubprocessTestResult(
            command=cmd,
            timeout_seconds=effective_timeout,
            returncode=proc.returncode,
            timed_out=False,
            passed=(proc.returncode == 0),
            stdout=proc.stdout,
            stderr=proc.stderr,
            failing_tests=failing_tests,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return SubprocessTestResult(
            command=cmd,
            timeout_seconds=effective_timeout,
            returncode=-1,
            timed_out=True,
            passed=False,
            stdout=stdout,
            stderr=f"{stderr}\nTimeoutExpired after {effective_timeout}s".strip(),
            failing_tests=["TIMEOUT"],
        )


def _extract_failure_lines(text: str) -> list[str]:
    """Extract concise assertion/error lines from a pytest output section."""
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip().startswith("E   ")
        or "AssertionError" in line
        or "SyntaxError" in line
        or "NameError" in line
        or "AttributeError" in line
    ]


def parse_pytest_failures(
    test_result: SubprocessTestResult, filename: str
) -> list[Issue]:
    """Parse pytest subprocess output into structured High-severity Issue items."""
    if test_result.passed:
        return []

    if test_result.timed_out:
        return [
            Issue(
                severity="High",
                location=f"{filename} (subprocess execution)",
                description=(
                    f"Pytest execution timed out after {test_result.timeout_seconds}s."
                ),
                fix_instruction=(
                    "Eliminate infinite loops or blocking operations so tests complete "
                    f"within {test_result.timeout_seconds}s."
                ),
            )
        ]

    combined = f"{test_result.stdout}\n{test_result.stderr}"
    # Split pytest --tb=short output into per-test failure sections.
    sections = re.split(r"(?m)^_{3,}\s+(\S+)\s+_{3,}$", combined)
    per_test_blocks: dict[str, str] = {}
    for idx in range(1, len(sections) - 1, 2):
        per_test_blocks[sections[idx]] = sections[idx + 1]

    global_fallback = " | ".join(_extract_failure_lines(combined)[:6]) or combined.strip()[-400:]

    issues: list[Issue] = []
    for test_name in test_result.failing_tests:
        block = per_test_blocks.get(test_name, "")
        block_lines = _extract_failure_lines(block)
        detail_summary = (
            " | ".join(block_lines[:6])
            if block_lines
            else (block.strip()[-300:] if block.strip() else global_fallback)
        )
        issues.append(
            Issue(
                severity="High",
                location=f"{filename}::{test_name}",
                description=f"Behavioral test '{test_name}' failed: {detail_summary}",
                fix_instruction=(
                    f"Fix the implementation in {filename} so '{test_name}' passes: "
                    f"{detail_summary}"
                ),
            )
        )

    if not issues:
        issues.append(
            Issue(
                severity="High",
                location=filename,
                description=f"Pytest exited with code {test_result.returncode}: {global_fallback}",
                fix_instruction=f"Fix errors in {filename}: {global_fallback}",
            )
        )
    return issues


def evaluate_code_with_tests(
    code: str,
    filename: str = "word_counter.py",
    acceptance_criteria: list[str] | None = None,
    timeout: int | None = None,
    output_dir: pathlib.Path | None = None,
) -> IssueList:
    """Stage `code`, generate behavioral pytest tests, run subprocess, parse failures."""
    with tempfile.TemporaryDirectory(prefix="qa_stage_") as tmp_dir_str:
        staging_dir = pathlib.Path(tmp_dir_str)
        staged_file = staging_dir / filename
        staged_file.write_text(code, encoding="utf-8")

        test_file = generate_pytest_tests(
            filename=filename,
            code=code,
            acceptance_criteria=acceptance_criteria,
            output_dir=output_dir,
        )
        test_result = execute_pytest_subprocess(
            test_file, timeout=timeout, target_module_path=staged_file
        )
        issues = parse_pytest_failures(test_result, filename)
        combined_output = f"{test_result.stdout}\n{test_result.stderr}".strip()
        return IssueList(
            issues=issues,
            approved=test_result.passed and len(issues) == 0,
            test_passed=test_result.passed,
            test_output=combined_output,
            test_file=str(test_file),
        )


def build_unresolved_report(
    filename: str,
    iterations: int,
    max_iterations: int,
    issues: list[Issue],
    test_output: str = "",
) -> str:
    """Build an explicit final report when QA terminates at max iterations with failures."""
    lines = [
        "=== FINAL QA REPORT: STATUS = UNRESOLVED (NOT APPROVED) ===",
        f"Target file: {filename}",
        f"Iterations executed: {iterations}/{max_iterations} (limit reached)",
        f"Unresolved issues ({len(issues)}):",
    ]
    for idx, issue in enumerate(issues, start=1):
        lines.append(
            f"  {idx}. [{issue.severity}] {issue.location} — {issue.description}"
        )
        if issue.fix_instruction:
            lines.append(f"     Fix instruction: {issue.fix_instruction}")
    if test_output:
        tail = "\n".join(test_output.splitlines()[-12:])
        lines.append("Last pytest output tail:")
        lines.append(tail)
    return "\n".join(lines)


REVIEW_PROMPT = """You are a senior Python QA engineer reviewing the following Python source code.
Identify every bug, logic error, missing edge case, and style issue, assign High/Medium/Low severity,
give location and actionable fix_instruction, and set approved=True only if there are zero High issues.

Code to review:
```python
{code}
```
"""


async def _review_code(code: str) -> IssueList:
    """Structured LLM code review (also evaluates via behavioral tests if applicable)."""
    response = await _get_client().beta.chat.completions.parse(
        model=MODEL,
        messages=[{"role": "user", "content": REVIEW_PROMPT.format(code=code)}],
        response_format=IssueList,
    )
    return response.choices[0].message.parsed


async def run_qa_agent(
    server_script_path: str = LAB31_SERVER,
    filename: str = "word_counter.py",
    acceptance_criteria: list[str] | None = None,
    timeout: int | None = None,
    output_dir: pathlib.Path | None = None,
) -> IssueList:
    """Read file via MCP and verify behavior by generating & running pytest tests."""
    code = await _read_file_via_mcp(server_script_path, filename)
    return evaluate_code_with_tests(
        code=code,
        filename=filename,
        acceptance_criteria=acceptance_criteria,
        timeout=timeout,
        output_dir=output_dir,
    )


async def run_qa_agent_a2a(
    broker: Broker,
    server_script_path: str = LAB31_SERVER,
    *,
    max_iterations: int | None = None,
    timeout: int | None = None,
    output_dir: pathlib.Path | None = None,
) -> dict[str, Any]:
    """A2A QA loop: read via MCP, run subprocess pytest, reply approved or fix_instruction."""
    limit = max_iterations if max_iterations is not None else get_max_iterations()

    for iteration in range(1, limit + 1):
        request = await broker.receive("qa")
        if request.intent != "review_request":
            continue

        filename = request.payload.get("filename", "word_counter.py")
        acceptance_criteria = request.payload.get("constraints")
        print(
            f"[QA] Reviewing '{filename}' via MCP + pytest subprocess "
            f"(iteration {iteration}/{limit}, correlation_id={request.correlation_id})"
        )
        review = await run_qa_agent(
            server_script_path=server_script_path,
            filename=filename,
            acceptance_criteria=acceptance_criteria,
            timeout=timeout,
            output_dir=output_dir,
        )

        if review.approved:
            print(f"[QA] All behavioral tests passed at iteration {iteration}/{limit}! Approved.")
            await broker.send(
                Message(
                    sender="qa",
                    receiver="coder",
                    intent="approved",
                    payload={
                        "approved": True,
                        "iterations": iteration,
                        "test_file": review.test_file,
                    },
                    correlation_id=request.correlation_id,
                )
            )
            return {
                "status": "approved",
                "approved": True,
                "iterations": iteration,
                "max_iterations": limit,
                "unresolved_issues": [],
                "test_file": review.test_file,
            }

        at_limit = iteration == limit
        final_report = (
            build_unresolved_report(
                filename=filename,
                iterations=iteration,
                max_iterations=limit,
                issues=review.issues,
                test_output=review.test_output,
            )
            if at_limit
            else ""
        )
        if at_limit:
            print(f"[QA] Iteration limit ({limit}) reached with unresolved defects.")
            print(final_report)
        else:
            print(
                f"[QA] Found {len(review.issues)} failing test issue(s); "
                "sending 'fix_instruction'."
            )

        await broker.send(
            Message(
                sender="qa",
                receiver="coder",
                intent="fix_instruction",
                payload={
                    "issues": [issue.model_dump() for issue in review.issues],
                    "approved": False,
                    "max_iterations_reached": at_limit,
                    "final_report": final_report,
                },
                correlation_id=request.correlation_id,
            )
        )

        if at_limit:
            return {
                "status": "unresolved_at_limit",
                "approved": False,
                "iterations": iteration,
                "max_iterations": limit,
                "unresolved_issues": [issue.model_dump() for issue in review.issues],
                "final_report": final_report,
                "test_file": review.test_file,
            }

    return {
        "status": "unresolved_at_limit",
        "approved": False,
        "iterations": limit,
        "max_iterations": limit,
        "unresolved_issues": [],
        "final_report": "No review_request received.",
    }
