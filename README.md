# Lab 3.4 — Full Three-Agent Pipeline Integration

**Module 3 · Section 4 · Lab 4**
Build Autonomous Multi-Agent Systems · Saras AI Institute

---

## Objective

Assemble the complete three-agent pipeline: PM analyses the requirement,
Coder fixes the code iteratively with QA feedback via A2A, and both
agents access the shared MCP file server. Everything is wired together
in a LangGraph `StateGraph`.

---

## What You Will Build

```
pm_agent.py   ← PM agent (you implement)
pipeline.py   ← LangGraph wiring (you implement)
```

### Pre-built (do not modify)

```
coder_agent.py  ← Coder agent + A2A loop (Lab 3.3)
qa_agent.py     ← QA agent + A2A wrapper  (Lab 3.2)
mcp_server.py   ← Shared file server      (Lab 3.1)
a2a.py          ← Message schema + Broker (Lab 3.3)
```

---

## Pipeline Architecture

```
User requirement
      ↓
┌─────────────┐  LangGraph state
│   pm_node   │  ──────────────→  spec: Spec
└──────┬──────┘
       ↓
┌─────────────┐  asyncio.gather
│ coder_node  │  ── run_coder_agent ──┐  A2A
│             │  ── run_qa_agent_a2a ─┘  messages
└──────┬──────┘
       ↓                    ↓
  final_code          MCP server (read_file)
       ↓
      END
```

---

## What to Implement

### `pm_agent.py`

**`Spec`** — Pydantic model:
```python
class Spec(BaseModel):
    goal:        str         # one-sentence restatement
    constraints: list[str]   # specific requirements
    filename:    str         # "word_counter.py"
```

**`run_pm_agent(requirement)`** — uses structured LLM output to return a `Spec`.

### `pipeline.py`

**`PipelineState`** — TypedDict:
```python
class PipelineState(TypedDict):
    requirement: str
    spec:        Spec | None
    final_code:  str
```

**`pm_node(state)`** — calls `run_pm_agent`, returns `{"spec": spec}`.

**`coder_node(state)`** — creates a `Broker`, runs Coder and QA concurrently:
```python
broker = Broker()
final_code, _ = await asyncio.gather(
    run_coder_agent(broker, MCP_SERVER),
    run_qa_agent_a2a(broker, MCP_SERVER),
)
return {"final_code": final_code}
```

**`build_pipeline()`** — assembles the `StateGraph`:
```python
graph = StateGraph(PipelineState)
graph.add_node("pm",    pm_node)
graph.add_node("coder", coder_node)
graph.set_entry_point("pm")
graph.add_edge("pm", "coder")
graph.add_edge("coder", END)
return graph.compile()
```

**`run_pipeline(requirement)`** — invokes the compiled graph:
```python
pipeline = build_pipeline()
return await pipeline.ainvoke({
    "requirement": requirement,
    "spec": None,
    "final_code": "",
})
```

---

## Setup

```bash
pip install -r requirements.txt
```

---

## Running

```bash
python main.py
```

You should see `[PM]`, `[Coder]`, and `[QA]` log lines as the pipeline runs.

---

## Tests

```bash
# Mocked suite (no LLM calls)
pytest

# Full live pipeline
pytest --run-llm
```

---

## Success Criteria

- [ ] `pytest` exits with 0 failures (mocked suite).
- [ ] `pm_node` runs before `coder_node` (verified by `test_pm_runs_before_coder`).
- [ ] Coder and QA receive the **same** `Broker` instance.
- [ ] `run_pipeline` returns a state with `spec` and `final_code` populated.
- [ ] `python main.py` completes end-to-end without errors.

---

## Three-Agent Architecture, Protocol Rationale & Rubric Evidence (C3.1–C3.6)

### 1. Three-Agent Team Diagram

```
User Requirement
      │
      ▼
┌──────────────────────────────────────────┐
│  PM Agent (pm_agent.py -> pm_node)       │
│  Produces structured Spec                │
│  (goal, constraints, filename)           │
└───────────────────┬──────────────────────┘
                    │ LangGraph StateGraph
                    ▼
┌──────────────────────────────────────────┐
│  Coder Agent (coder_agent.py)            │
│  1. Generate initial fix                 │
│  2. Self-Reflect & Revise BEFORE QA      │
│  3. Write file to project_files/         │
│  4. Apply fixes from QA feedback         │
└───────────────────┬──────────────────────┘
                    │
         A2A Broker (a2a.py)
   review_request ──┼──▶  ┌──────────────────────────────────────────┐
                    │     │  QA Agent (agents/qa_agent.py)           │
                    │     │  1. Read code via MCP stdio (read_file)  │
                    │     │  2. Generate behavioral pytest tests     │
   fix_instruction ─┼◀──  │  3. Execute pytest subprocess w/ timeout │
      / approved    │     │  4. Parse failures -> IssueList / Report │
                    │     └────────────────────┬─────────────────────┘
                    │                          │ MCP stdio JSON-RPC
                    │                          ▼
                    │     ┌──────────────────────────────────────────┐
                    └────▶│  Shared MCP Server (mcp_server.py)       │
                          │  Tool: read_file (traversal protected)   │
                          │  Resource: file://project/listing        │
                          └──────────────────────────────────────────┘
```

### 2. Selected Protocols & Rationale

- **MCP (Official Python `mcp` SDK over stdio — `mcp_server.py`):**
  Used for the **agent-to-tool / file-system boundary**. Neither Coder nor QA imports the other's modules; QA reads target files strictly across a separate subprocess boundary via `read_file`, with path-traversal protection (`..`, absolute paths, and paths escaping `project_files/` rejected) and protocol invocation logs on `stderr`.
- **A2A (In-process `Message` + `Broker` — `a2a.py`):**
  Used for **peer-to-peer agent coordination** between Coder and QA. Every message enforces valid `sender`/`receiver` (`"coder"`, `"qa"`), valid `intent` (`"review_request"`, `"fix_instruction"`, `"approved"`), `sender != receiver`, and UUID4 `correlation_id` tracking so responses always match their triggering request.

### 3. Configuration & Linked-List Demo

- `QA_MAX_ITERATIONS`: Configurable environment variable controlling the maximum Coder ↔ QA revision iterations (defaults to `5`). If defects remain unresolved at the limit, QA emits a `STATUS: UNRESOLVED (NOT APPROVED)` final report without hiding failures.
- `QA_TEST_TIMEOUT`: Subprocess execution timeout in seconds for generated `pytest` runs (defaults to `30`).
- **Linked-List Demo (`project_files/linked_list.py`):** Demonstrates `LinkedList` (`append`, `delete`, `search`, `to_list`) verified by QA-generated behavioral `pytest` assertions across all four methods.

### 4. Verification Commands

```bash
# Original Lab 3.4 mocked + live suites
PYTHONPATH=. python -m pytest test_lab34.py
PYTHONPATH=. python -m pytest test_lab34.py --run-llm

# Full rubric verification suite (C3.1-C3.6 + Linked-List 4-method demo)
PYTHONPATH=. python -m pytest test_rubric_verification.py

# Persisted generated behavioral tests for word_counter.py and linked_list.py
python -m pytest generated_tests/test_word_counter_qa.py generated_tests/test_linked_list_qa.py -o testpaths=.
```

### 5. Captured Verification Run Logs

#### Live Three-Agent Pipeline (`python main.py`)

```text
[PM] Analysing requirement and generating Spec...
[PM] Spec ready -> target='word_counter.py', 7 constraint(s)
[Coder] Iteration 1/5: preparing code...
[Coder][Self-Reflection] Critique: Potential issues: the regex does not count words containing internal hyphens or non-ASCII letters...
[Coder] Sending review_request (correlation_id=44a1bbfa-8957-4b0f-a0d0-9ac2a3466222)
[A2A Broker] coder -> qa intent=review_request correlation_id=44a1bbfa-8957-4b0f-a0d0-9ac2a3466222
[MCP Server] call_tool: name='read_file', arguments={'path': 'word_counter.py'}
[QA] Reviewing 'word_counter.py' via MCP + pytest subprocess (iteration 1/5, correlation_id=44a1bbfa-8957-4b0f-a0d0-9ac2a3466222)
[QA] Running pytest subprocess (timeout=30s): python -m pytest generated_tests\test_word_counter_qa.py -v --tb=short -o testpaths=.
[QA] All behavioral tests passed at iteration 1/5! Approved.
[A2A Broker] qa -> coder intent=approved correlation_id=44a1bbfa-8957-4b0f-a0d0-9ac2a3466222
[Coder] Code approved by QA on iteration 1/5!
```

#### Controlled Revision & Non-Converging Limit Logs (`test_rubric_verification.py`)

```text
[A2A Broker] coder -> qa intent=review_request correlation_id=b253ec94-17c8-4751-81f0-f403d31b5cf8
[MCP Server] call_tool: name='read_file', arguments={'path': 'word_counter.py'}
[QA] Found 3 failing test issue(s); sending 'fix_instruction'.
[A2A Broker] qa -> coder intent=fix_instruction correlation_id=b253ec94-17c8-4751-81f0-f403d31b5cf8
[Coder] Received 3 issue(s) from QA; revising...
[Coder] Iteration 2/3: preparing code...
[QA] All behavioral tests passed at iteration 2/3! Approved.

# Forced non-converging run at QA_MAX_ITERATIONS=2:
[QA] Iteration limit (2) reached with unresolved defects.
=== FINAL QA REPORT: STATUS = UNRESOLVED (NOT APPROVED) ===
Target file: word_counter.py
Iterations executed: 2/2 (limit reached)
```

#### Verification Summary

- `test_lab34.py --run-llm`: **21 passed** (0 failed)
- `test_rubric_verification.py`: **10 passed** (0 failed)
- `generated_tests/test_word_counter_qa.py` + `generated_tests/test_linked_list_qa.py`: **9 passed** (5 `word_counter` + 4 `linked_list`)


