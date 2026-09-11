"""
tests/test_lab34.py
===================
Black-box test suite for Lab 3.4.

All mocked tests run without live LLM calls or MCP subprocesses.

Run normally:        pytest
Run with live calls: pytest --run-llm
"""

import asyncio
import pathlib
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

LAB_ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(LAB_ROOT))

REQUIREMENT = (
    "Fix word_counter.py so it correctly counts word frequencies "
    "case-insensitively and strips punctuation before counting."
)

MOCK_CONSTRAINTS = [
    "Words must be lowercased before counting",
    "Punctuation must be stripped before counting",
    "top_n_words must return most frequent words in descending order",
]

FIXED_CODE = '''\
def count_words(text: str) -> dict[str, int]:
    counts = {}
    for word in text.split():
        word = word.lower().strip(".,!?")
        counts[word] = counts.get(word, 0) + 1
    return counts

def top_n_words(counts: dict[str, int], n: int) -> dict[str, int]:
    return dict(sorted(counts.items(), key=lambda x: x[1], reverse=True)[:n])
'''


# ---------------------------------------------------------------------------
# Mock helpers
# ---------------------------------------------------------------------------

def _mock_pm_response(spec):
    """Patch _get_client in pm_agent to return a pre-built Spec."""
    mock_choice = MagicMock()
    mock_choice.message.parsed = spec
    mock_completion = MagicMock()
    mock_completion.choices = [mock_choice]
    mock_parse = AsyncMock(return_value=mock_completion)
    mock_client = MagicMock()
    mock_client.beta.chat.completions.parse = mock_parse
    return patch("pm_agent._get_client", return_value=mock_client)


def _mock_coder_loop(final_code: str):
    """Patch run_coder_agent to return final_code immediately."""
    return patch(
        "pipeline.run_coder_agent",
        new=AsyncMock(return_value=final_code),
    )


def _mock_qa_loop():
    """Patch run_qa_agent_a2a to return None immediately."""
    return patch(
        "pipeline.run_qa_agent_a2a",
        new=AsyncMock(return_value=None),
    )


# ---------------------------------------------------------------------------
# Tests: Spec model
# ---------------------------------------------------------------------------

class TestSpecModel:
    def test_spec_has_required_fields(self):
        from pm_agent import Spec
        spec = Spec(
            goal="Fix word counter",
            constraints=["lowercase words", "strip punctuation"],
            filename="word_counter.py",
        )
        assert spec.goal == "Fix word counter"
        assert len(spec.constraints) == 2
        assert spec.filename == "word_counter.py"

    def test_spec_constraints_is_list(self):
        from pm_agent import Spec
        spec = Spec(goal="g", constraints=[], filename="f.py")
        assert isinstance(spec.constraints, list)

    def test_spec_missing_field_raises(self):
        from pm_agent import Spec
        import pydantic
        with pytest.raises((pydantic.ValidationError, TypeError)):
            Spec(goal="g", filename="f.py")  # missing constraints


# ---------------------------------------------------------------------------
# Tests: run_pm_agent
# ---------------------------------------------------------------------------

class TestRunPmAgent:
    async def test_returns_spec(self):
        from pm_agent import Spec, run_pm_agent
        mock_spec = Spec(
            goal="Fix the word frequency counter.",
            constraints=MOCK_CONSTRAINTS,
            filename="word_counter.py",
        )
        with _mock_pm_response(mock_spec):
            result = await run_pm_agent(REQUIREMENT)
        assert hasattr(result, "goal")
        assert hasattr(result, "constraints")
        assert hasattr(result, "filename")

    async def test_filename_is_word_counter(self):
        from pm_agent import Spec, run_pm_agent
        mock_spec = Spec(
            goal="Fix the word frequency counter.",
            constraints=MOCK_CONSTRAINTS,
            filename="word_counter.py",
        )
        with _mock_pm_response(mock_spec):
            result = await run_pm_agent(REQUIREMENT)
        assert result.filename == "word_counter.py"

    async def test_constraints_is_nonempty_list(self):
        from pm_agent import Spec, run_pm_agent
        mock_spec = Spec(
            goal="Fix the word frequency counter.",
            constraints=MOCK_CONSTRAINTS,
            filename="word_counter.py",
        )
        with _mock_pm_response(mock_spec):
            result = await run_pm_agent(REQUIREMENT)
        assert isinstance(result.constraints, list)
        assert len(result.constraints) > 0

    async def test_calls_llm_with_requirement(self):
        from pm_agent import Spec, run_pm_agent
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")
        with _mock_pm_response(mock_spec) as mock_patch:
            await run_pm_agent(REQUIREMENT)
        mock_client = mock_patch.return_value
        mock_client.beta.chat.completions.parse.assert_called_once()
        call_args = mock_client.beta.chat.completions.parse.call_args
        messages = call_args.kwargs.get("messages", [])
        all_content = " ".join(m.get("content", "") for m in messages)
        assert "word_counter" in all_content.lower() or "requirement" in all_content.lower()


# ---------------------------------------------------------------------------
# Tests: PipelineState
# ---------------------------------------------------------------------------

class TestPipelineState:
    def test_pipeline_state_has_required_keys(self):
        from pipeline import PipelineState
        from pm_agent import Spec
        state: PipelineState = {
            "requirement": REQUIREMENT,
            "spec": None,
            "final_code": "",
        }
        assert "requirement" in state
        assert "spec" in state
        assert "final_code" in state

    def test_pipeline_state_spec_can_be_none(self):
        from pipeline import PipelineState
        state: PipelineState = {
            "requirement": REQUIREMENT,
            "spec": None,
            "final_code": "",
        }
        assert state["spec"] is None


# ---------------------------------------------------------------------------
# Tests: pm_node
# ---------------------------------------------------------------------------

class TestPmNode:
    async def test_returns_spec_in_state(self):
        from pm_agent import Spec
        from pipeline import pm_node
        mock_spec = Spec(goal="Fix it", constraints=["c1"], filename="word_counter.py")
        with _mock_pm_response(mock_spec):
            result = await pm_node({"requirement": REQUIREMENT, "spec": None, "final_code": ""})
        assert "spec" in result
        assert result["spec"].goal == "Fix it"

    async def test_reads_requirement_from_state(self):
        from pm_agent import Spec
        from pipeline import pm_node
        received = []
        original = __import__("pm_agent").run_pm_agent

        async def capturing(req):
            received.append(req)
            return Spec(goal="g", constraints=["c"], filename="word_counter.py")

        with patch("pipeline.run_pm_agent", capturing):
            await pm_node({"requirement": REQUIREMENT, "spec": None, "final_code": ""})

        assert received[0] == REQUIREMENT


# ---------------------------------------------------------------------------
# Tests: coder_node
# ---------------------------------------------------------------------------

class TestCoderNode:
    async def test_returns_final_code_in_state(self):
        from pm_agent import Spec
        from pipeline import coder_node
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")
        with _mock_coder_loop(FIXED_CODE), _mock_qa_loop():
            result = await coder_node({
                "requirement": REQUIREMENT,
                "spec": mock_spec,
                "final_code": "",
            })
        assert "final_code" in result
        assert result["final_code"] == FIXED_CODE

    async def test_runs_coder_and_qa_concurrently(self):
        """Both run_coder_agent and run_qa_agent_a2a must be called."""
        from pm_agent import Spec
        from pipeline import coder_node
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")

        coder_called = []
        qa_called = []

        async def fake_coder(broker, server):
            coder_called.append(True)
            return FIXED_CODE

        async def fake_qa(broker, server):
            qa_called.append(True)
            return None

        with patch("pipeline.run_coder_agent", fake_coder), \
             patch("pipeline.run_qa_agent_a2a", fake_qa):
            await coder_node({
                "requirement": REQUIREMENT,
                "spec": mock_spec,
                "final_code": "",
            })

        assert len(coder_called) == 1, "run_coder_agent must be called once"
        assert len(qa_called) == 1, "run_qa_agent_a2a must be called once"

    async def test_creates_broker_for_agents(self):
        """A Broker must be created and passed to both agents."""
        from pm_agent import Spec
        from pipeline import coder_node
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")

        brokers_seen = set()

        async def fake_coder(broker, server):
            brokers_seen.add(id(broker))
            return FIXED_CODE

        async def fake_qa(broker, server):
            brokers_seen.add(id(broker))
            return None

        with patch("pipeline.run_coder_agent", fake_coder), \
             patch("pipeline.run_qa_agent_a2a", fake_qa):
            await coder_node({
                "requirement": REQUIREMENT,
                "spec": mock_spec,
                "final_code": "",
            })

        assert len(brokers_seen) == 1, \
            "Coder and QA must share the same Broker instance"


# ---------------------------------------------------------------------------
# Tests: build_pipeline and run_pipeline
# ---------------------------------------------------------------------------

class TestBuildPipeline:
    def test_returns_compiled_graph(self):
        from pipeline import build_pipeline
        with _mock_coder_loop(FIXED_CODE), _mock_qa_loop():
            pipeline = build_pipeline()
        assert pipeline is not None
        assert hasattr(pipeline, "ainvoke"), \
            "build_pipeline must return a compiled LangGraph (has ainvoke)"

    def test_pipeline_has_pm_and_coder_nodes(self):
        from pipeline import build_pipeline
        pipeline = build_pipeline()
        # LangGraph compiled graphs expose their node names
        node_names = set(pipeline.get_graph().nodes.keys())
        assert "pm" in node_names, "Graph must have a 'pm' node"
        assert "coder" in node_names, "Graph must have a 'coder' node"


class TestRunPipeline:
    async def test_returns_state_with_all_keys(self):
        from pm_agent import Spec
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")
        with _mock_pm_response(mock_spec), \
             _mock_coder_loop(FIXED_CODE), \
             _mock_qa_loop():
            from pipeline import run_pipeline
            state = await run_pipeline(REQUIREMENT)

        assert "requirement" in state
        assert "spec" in state
        assert "final_code" in state

    async def test_spec_populated_after_pm(self):
        from pm_agent import Spec
        mock_spec = Spec(
            goal="Fix the word frequency counter.",
            constraints=MOCK_CONSTRAINTS,
            filename="word_counter.py",
        )
        with _mock_pm_response(mock_spec), \
             _mock_coder_loop(FIXED_CODE), \
             _mock_qa_loop():
            from pipeline import run_pipeline
            state = await run_pipeline(REQUIREMENT)

        assert state["spec"] is not None
        assert state["spec"].goal == "Fix the word frequency counter."

    async def test_final_code_populated_after_coder(self):
        from pm_agent import Spec
        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")
        with _mock_pm_response(mock_spec), \
             _mock_coder_loop(FIXED_CODE), \
             _mock_qa_loop():
            from pipeline import run_pipeline
            state = await run_pipeline(REQUIREMENT)

        assert state["final_code"] == FIXED_CODE

    async def test_pm_runs_before_coder(self):
        """PM node must complete before Coder node starts."""
        from pm_agent import Spec
        call_order = []

        mock_spec = Spec(goal="g", constraints=["c"], filename="word_counter.py")

        async def fake_pm(req):
            call_order.append("pm")
            return mock_spec

        async def fake_coder(broker, server):
            call_order.append("coder")
            return FIXED_CODE

        with patch("pipeline.run_pm_agent", fake_pm), \
             patch("pipeline.run_coder_agent", fake_coder), \
             _mock_qa_loop():
            from pipeline import run_pipeline
            await run_pipeline(REQUIREMENT)

        assert call_order.index("pm") < call_order.index("coder"), \
            "PM must run before Coder"


# ---------------------------------------------------------------------------
# Live end-to-end test
# ---------------------------------------------------------------------------

@pytest.mark.llm
async def test_live_full_pipeline():
    """Full pipeline with real LLM, MCP server, and A2A loop.

    Run with:  pytest --run-llm
    Requires:  HELICONE_API_KEY
    """
    from pipeline import run_pipeline

    state = await run_pipeline(REQUIREMENT)

    assert state["spec"] is not None, "PM must produce a Spec"
    assert len(state["spec"].constraints) > 0, "Spec must have constraints"
    assert isinstance(state["final_code"], str), "Coder must produce code"
    assert len(state["final_code"]) > 0, "Final code must not be empty"
    assert "lower" in state["final_code"], \
        "Fixed code should contain .lower() for the case bug"
