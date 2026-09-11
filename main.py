"""
Lab 3.4 — main.py
=================
Entry point. Runs the full three-agent pipeline.

Usage
-----
    python main.py
"""

import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from pipeline import run_pipeline

REQUIREMENT = (
    "Fix word_counter.py so it correctly counts word frequencies. "
    "Words must be compared case-insensitively and punctuation must be "
    "stripped before counting. The top_n_words function must return the "
    "most frequent words in descending order."
)


async def main() -> None:
    print("=" * 60)
    print("Lab 3.4 — Full Three-Agent Pipeline")
    print("PM → Coder ↔ QA (via A2A) → MCP Server")
    print("=" * 60)
    print(f"\nRequirement:\n  {REQUIREMENT}\n")

    state = await run_pipeline(REQUIREMENT)

    print("\n" + "=" * 60)
    print("Pipeline complete.")
    print("=" * 60)

    if state.get("spec"):
        print(f"\nPM Spec:")
        print(f"  Goal: {state['spec'].goal}")
        for c in state["spec"].constraints:
            print(f"  • {c}")

    print(f"\nFinal code written to project_files/word_counter.py")
    print("\n--- Final Code ---")
    print(state.get("final_code", ""))


if __name__ == "__main__":
    asyncio.run(main())
