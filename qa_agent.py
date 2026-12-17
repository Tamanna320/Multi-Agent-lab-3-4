"""
Lab 3.4 -- qa_agent.py
======================
Re-exports the full QA agent implementation from `agents/qa_agent.py` so both
`from qa_agent import run_qa_agent_a2a` (used by `pipeline.py` and `test_lab34.py`)
and `from agents.qa_agent import ...` refer to the exact same implementation.
"""

from agents.qa_agent import (
    DEFAULT_MAX_ITERATIONS,
    GENERATED_TESTS_DIR,
    LAB31_SERVER,
    LAB_DIR,
    MODEL,
    PROJECT_DIR,
    QA_TEST_TIMEOUT,
    REVIEW_PROMPT,
    Issue,
    IssueList,
    SubprocessTestResult,
    _get_client,
    _read_file_via_mcp,
    _review_code,
    build_unresolved_report,
    evaluate_code_with_tests,
    execute_pytest_subprocess,
    generate_pytest_tests,
    get_max_iterations,
    parse_pytest_failures,
    run_qa_agent,
    run_qa_agent_a2a,
)

__all__ = [
    "DEFAULT_MAX_ITERATIONS",
    "GENERATED_TESTS_DIR",
    "LAB31_SERVER",
    "LAB_DIR",
    "MODEL",
    "PROJECT_DIR",
    "QA_TEST_TIMEOUT",
    "REVIEW_PROMPT",
    "Issue",
    "IssueList",
    "SubprocessTestResult",
    "_get_client",
    "_read_file_via_mcp",
    "_review_code",
    "build_unresolved_report",
    "evaluate_code_with_tests",
    "execute_pytest_subprocess",
    "generate_pytest_tests",
    "get_max_iterations",
    "parse_pytest_failures",
    "run_qa_agent",
    "run_qa_agent_a2a",
]
