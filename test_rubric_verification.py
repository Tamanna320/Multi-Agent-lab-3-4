"""
test_rubric_verification.py
===========================
Comprehensive automated verification for Grading Criteria C3.1 - C3.6 in Lab 3.4.

All tests run real subprocess pytest executions, real MCP stdio server calls,
and real A2A Broker message exchanges (mocking only LLM calls so the suite
runs deterministically and offline).
"""

import asyncio
import os
import pathlib
import sys
from unittest.mock import patch

import pytest

LAB_ROOT = pathlib.Path(__file__).resolve().parent
if str(LAB_ROOT) not in sys.path:
    sys.path.insert(0, str(LAB_ROOT))

PROJECT_DIR = LAB_ROOT / "project_files"
MCP_SERVER = str(LAB_ROOT / "mcp_server.py")

BUGGY_WORD_COUNTER = '''\
def count_words(text: str) -> dict[str, int]:
    counts = {}
    for word in text.split():
        counts[word] = counts.get(word, 0) + 1
    return counts


def top_n_words(counts, n):
    sorted_words = sorted(counts.items(), key=lambda x: x[1])
    return dict(sorted_words[:n])
'''

PARTIAL_WORD_COUNTER = '''\
def count_words(text: str) -> dict[str, int]:
    counts = {}
    for word in text.split():
        word = word.lower()
        counts[word] = counts.get(word, 0) + 1
    return counts


def top_n_words(counts: dict[str, int], n: int) -> dict[str, int]:
    sorted_words = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return dict(sorted_words[:n])
'''

FIXED_WORD_COUNTER = '''\
import string


def count_words(text: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for word in text.split():
        cleaned = word.strip(string.punctuation).lower()
        if cleaned:
            counts[cleaned] = counts.get(cleaned, 0) + 1
    return counts


def top_n_words(counts: dict[str, int], n: int) -> dict[str, int]:
    if n <= 0:
        return {}
    sorted_words = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return dict(sorted_words[:n])
'''


@pytest.fixture
def restore_word_counter():
    """Guarantee project_files/word_counter.py is restored after live-disk tests."""
    target = PROJECT_DIR / "word_counter.py"
    original = target.read_text(encoding="utf-8")
    try:
        yield target
    finally:
        target.write_text(original, encoding="utf-8")


# ---------------------------------------------------------------------------
# C3.1: Generate and execute meaningful QA tests (with enforced timeout)
# ---------------------------------------------------------------------------

class TestC31MeaningfulQATests:
    def test_issue_list_schema_enforces_approved_false_on_high_or_failed_test(self):
        from agents.qa_agent import Issue, IssueList

        il_high = IssueList(
            issues=[
                Issue(
                    severity="High",
                    location="count_words",
                    description="Fails case test",
                    fix_instruction="Lowercase tokens",
                )
            ],
            approved=True,
            test_passed=True,
        )
        assert il_high.approved is False

        il_failed_test = IssueList(
            issues=[],
            approved=True,
            test_passed=False,
        )
        assert il_failed_test.approved is False

    def test_generates_and_runs_pytest_subprocess_catching_buggy_code(self, tmp_path):
        from agents.qa_agent import evaluate_code_with_tests

        result = evaluate_code_with_tests(
            code=BUGGY_WORD_COUNTER,
            filename="word_counter.py",
            timeout=20,
            output_dir=tmp_path,
        )
        test_file = pathlib.Path(result.test_file)
        assert test_file.exists(), "QA must write a real pytest file to disk"
        assert "assert " in test_file.read_text(encoding="utf-8")
        assert result.test_passed is False
        assert result.approved is False
        assert len(result.issues) >= 1
        assert all(i.fix_instruction for i in result.issues)
        assert "FAILED" in result.test_output

    def test_subprocess_enforces_timeout(self, tmp_path):
        from agents.qa_agent import execute_pytest_subprocess, parse_pytest_failures

        slow_test = tmp_path / "test_slow_timeout.py"
        slow_test.write_text(
            "import time\n\ndef test_hang():\n    time.sleep(5)\n",
            encoding="utf-8",
        )
        res = execute_pytest_subprocess(slow_test, cwd=tmp_path, timeout=1)
        assert res.timed_out is True
        assert res.passed is False
        issues = parse_pytest_failures(res, "slow.py")
        assert len(issues) == 1
        assert "timed out" in issues[0].description.lower()


# ---------------------------------------------------------------------------
# C3.2: Use QA feedback to revise code (Coder -> QA -> Coder -> QA)
# ---------------------------------------------------------------------------

class TestC32QAFeedbackRevisionLoop:
    async def test_controlled_failing_case_drives_coder_revision(
        self, restore_word_counter, tmp_path
    ):
        import coder_agent
        from a2a import Broker
        from agents.qa_agent import run_qa_agent_a2a

        received_feedback: list[list[dict]] = []

        async def fake_generate(orig: str) -> str:
            return BUGGY_WORD_COUNTER

        async def fake_reflect(code: str, filename: str = "word_counter.py") -> tuple[str, str]:
            # Keep one bug intentionally so QA must catch it and drive a revision.
            return ("Initial reflection left punctuation unstripped.", PARTIAL_WORD_COUNTER)

        async def fake_apply_fixes(code: str, issues: list[dict]) -> str:
            received_feedback.append(issues)
            return FIXED_WORD_COUNTER

        broker = Broker()
        with patch("coder_agent._generate_initial_code", fake_generate), \
             patch("coder_agent._self_reflect", fake_reflect), \
             patch("coder_agent._apply_fixes", fake_apply_fixes):
            final_code, qa_summary = await asyncio.gather(
                coder_agent.run_coder_agent(broker, MCP_SERVER, max_iterations=3),
                run_qa_agent_a2a(broker, MCP_SERVER, max_iterations=3, output_dir=tmp_path),
            )

        assert len(received_feedback) == 1, "QA failure must trigger _apply_fixes"
        assert any(
            "punctuation" in (i.get("description", "") + i.get("fix_instruction", "")).lower()
            or "count_words" in i.get("location", "").lower()
            for i in received_feedback[0]
        )
        assert qa_summary["status"] == "approved"
        assert qa_summary["approved"] is True
        assert qa_summary["iterations"] == 2
        assert "string.punctuation" in final_code


# ---------------------------------------------------------------------------
# C3.3: Terminate without hiding unresolved defects
# ---------------------------------------------------------------------------

class TestC33TerminationAndUnresolvedReport:
    def test_max_iterations_defaults_to_5_and_reads_env(self, monkeypatch):
        from agents.qa_agent import get_max_iterations as qa_limit
        from coder_agent import get_max_iterations as coder_limit

        monkeypatch.delenv("QA_MAX_ITERATIONS", raising=False)
        assert qa_limit() == 5
        assert coder_limit() == 5

        monkeypatch.setenv("QA_MAX_ITERATIONS", "2")
        assert qa_limit() == 2
        assert coder_limit() == 2

    async def test_forced_non_converging_exit_exposes_unresolved_report(
        self, restore_word_counter, monkeypatch, tmp_path
    ):
        import coder_agent
        from a2a import Broker
        from agents.qa_agent import run_qa_agent_a2a

        monkeypatch.setenv("QA_MAX_ITERATIONS", "2")

        async def fake_generate(orig: str) -> str:
            return BUGGY_WORD_COUNTER

        async def fake_reflect(code: str, filename: str = "word_counter.py") -> tuple[str, str]:
            return ("Draft still buggy.", BUGGY_WORD_COUNTER)

        async def fake_apply_fixes(code: str, issues: list[dict]) -> str:
            # Simulate a non-converging coder that never resolves the defects.
            return BUGGY_WORD_COUNTER

        broker = Broker()
        with patch("coder_agent._generate_initial_code", fake_generate), \
             patch("coder_agent._self_reflect", fake_reflect), \
             patch("coder_agent._apply_fixes", fake_apply_fixes):
            _, qa_summary = await asyncio.gather(
                coder_agent.run_coder_agent(broker, MCP_SERVER),
                run_qa_agent_a2a(broker, MCP_SERVER, output_dir=tmp_path),
            )

        assert qa_summary["iterations"] == 2
        assert qa_summary["max_iterations"] == 2
        assert qa_summary["approved"] is False
        assert qa_summary["status"] == "unresolved_at_limit"
        assert len(qa_summary["unresolved_issues"]) >= 1
        assert "UNRESOLVED" in qa_summary["final_report"]
        assert "NOT APPROVED" in qa_summary["final_report"]


# ---------------------------------------------------------------------------
# C3.4: Apply self-reflection before QA
# ---------------------------------------------------------------------------

class TestC34SelfReflectionBeforeQA:
    async def test_self_reflection_revises_code_before_qa_sees_it(
        self, restore_word_counter, tmp_path
    ):
        import coder_agent
        from a2a import Broker
        from agents.qa_agent import run_qa_agent_a2a

        trace: list[str] = []
        qa_seen_codes: list[str] = []

        async def fake_generate(orig: str) -> str:
            return BUGGY_WORD_COUNTER

        async def fake_reflect(code: str, filename: str = "word_counter.py") -> tuple[str, str]:
            assert "strip(string.punctuation)" not in code
            return (
                "Added .lower(), punctuation stripping, and descending sort.",
                FIXED_WORD_COUNTER,
            )

        from agents import qa_agent as qa_mod
        original_eval = qa_mod.evaluate_code_with_tests

        def spy_eval(code: str, **kwargs):
            qa_seen_codes.append(code)
            return original_eval(code, **kwargs)

        broker = Broker()
        with patch("coder_agent._generate_initial_code", fake_generate), \
             patch("coder_agent._self_reflect", fake_reflect), \
             patch("agents.qa_agent.evaluate_code_with_tests", spy_eval):
            final_code, qa_summary = await asyncio.gather(
                coder_agent.run_coder_agent(broker, MCP_SERVER, max_iterations=2, trace=trace),
                run_qa_agent_a2a(broker, MCP_SERVER, max_iterations=2, output_dir=tmp_path),
            )

        assert trace[:4] == ["generate", "self_reflect", "write", "review_request"]
        assert qa_summary["iterations"] == 1
        assert qa_summary["approved"] is True
        assert len(qa_seen_codes) == 1
        assert "string.punctuation" in qa_seen_codes[0]
        assert final_code == FIXED_WORD_COUNTER


# ---------------------------------------------------------------------------
# C3.5: Use an implemented communication protocol (MCP + A2A)
# ---------------------------------------------------------------------------

class TestC35CommunicationProtocols:
    async def test_a2a_schema_and_broker_history_and_mcp_read(
        self, restore_word_counter, tmp_path
    ):
        import coder_agent
        from a2a import Broker, Message
        from agents.qa_agent import _read_file_via_mcp, run_qa_agent_a2a

        with pytest.raises(ValueError):
            Message(sender="coder", receiver="qa", intent="invalid_intent", payload={})

        mcp_text = await _read_file_via_mcp(MCP_SERVER, "word_counter.py")
        assert "def count_words" in mcp_text

        async def fake_generate(orig: str) -> str:
            return BUGGY_WORD_COUNTER

        async def fake_reflect(code: str, filename: str = "word_counter.py") -> tuple[str, str]:
            return ("Fixed all bugs during self-reflection.", FIXED_WORD_COUNTER)

        broker = Broker()
        with patch("coder_agent._generate_initial_code", fake_generate), \
             patch("coder_agent._self_reflect", fake_reflect):
            await asyncio.gather(
                coder_agent.run_coder_agent(broker, MCP_SERVER, max_iterations=2),
                run_qa_agent_a2a(broker, MCP_SERVER, max_iterations=2, output_dir=tmp_path),
            )

        assert [m.intent for m in broker.history] == ["review_request", "approved"]
        assert broker.history[0].correlation_id == broker.history[1].correlation_id


# ---------------------------------------------------------------------------
# C3.6: Linked-List 4-method demo & README architecture/protocol docs
# ---------------------------------------------------------------------------

class TestC36LinkedListDemoAndDocs:
    def test_linked_list_demo_passes_generated_behavioral_tests(self, tmp_path):
        from agents.qa_agent import evaluate_code_with_tests

        ll_code = (PROJECT_DIR / "linked_list.py").read_text(encoding="utf-8")
        result = evaluate_code_with_tests(
            code=ll_code,
            filename="linked_list.py",
            acceptance_criteria=[
                "append adds elements to the tail",
                "delete removes first matching value and returns bool",
                "search returns True if present else False",
                "to_list returns elements in order",
            ],
            timeout=20,
            output_dir=tmp_path,
        )
        test_src = pathlib.Path(result.test_file).read_text(encoding="utf-8")
        for method in ("append", "delete", "search", "to_list"):
            assert method in test_src
        assert result.test_passed is True
        assert result.approved is True

    def test_readme_explains_three_agents_and_protocol_rationale(self):
        readme = (LAB_ROOT / "README.md").read_text(encoding="utf-8")
        for keyword in ("PM", "Coder", "QA", "MCP", "A2A", "QA_MAX_ITERATIONS"):
            assert keyword in readme, f"README.md missing expected section/keyword: {keyword}"
