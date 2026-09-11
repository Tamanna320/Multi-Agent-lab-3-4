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
