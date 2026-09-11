"""
Lab 3.4 -- pipeline.py
======================
Wire PM, Coder, and QA into a LangGraph StateGraph.

PipelineState fields
--------------------
    requirement: str        -- set at start
    spec:        Spec|None  -- set by pm_node
    final_code:  str        -- set by coder_node

Graph:  START -> pm_node -> coder_node -> END

Do NOT change MCP_SERVER or the imports below.
"""

import asyncio
import pathlib
from typing import TypedDict

from langgraph.graph import StateGraph, END

from a2a import Broker
from coder_agent import run_coder_agent
from pm_agent import Spec, run_pm_agent
from qa_agent import run_qa_agent_a2a

MCP_SERVER = "./mcp_server.py"


# TODO 1 -- Define PipelineState
# class PipelineState(TypedDict):
#     requirement: str
#     spec:        Spec | None
#     final_code:  str
raise NotImplementedError("TODO 1: Define PipelineState.")


# TODO 2 -- pm_node
async def pm_node(state: "PipelineState") -> dict:
    """Call run_pm_agent(state["requirement"]), return {"spec": spec}."""
    raise NotImplementedError("TODO 2: Implement pm_node.")


# TODO 3 -- coder_node
async def coder_node(state: "PipelineState") -> dict:
    """Create Broker, run Coder + QA via asyncio.gather, return {"final_code": str}."""
    raise NotImplementedError("TODO 3: Implement coder_node.")


# TODO 4 -- build_pipeline
def build_pipeline():
    """Build and compile StateGraph: pm_node -> coder_node -> END."""
    raise NotImplementedError("TODO 4: Implement build_pipeline.")


# TODO 5 -- run_pipeline
async def run_pipeline(requirement: str) -> "PipelineState":
    """Invoke compiled pipeline with initial state, return final state."""
    raise NotImplementedError("TODO 5: Implement run_pipeline.")
