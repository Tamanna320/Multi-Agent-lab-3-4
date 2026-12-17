"""
Lab 3.4 -- a2a.py
=================
A2A message schema and in-process broker carried forward from Lab 3.3,
augmented with `Broker.history` for protocol auditability.
"""

import asyncio
import uuid
from dataclasses import dataclass, field
from typing import Any

VALID_AGENTS = {"coder", "qa"}
VALID_INTENTS = {"review_request", "fix_instruction", "approved"}


@dataclass
class Message:
    """Validated Agent-to-Agent (A2A) message envelope."""

    sender: str
    receiver: str
    intent: str
    payload: dict[str, Any]
    correlation_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def __post_init__(self) -> None:
        if self.sender not in VALID_AGENTS:
            raise ValueError(
                f"Invalid sender '{self.sender}'. Must be one of {sorted(VALID_AGENTS)}."
            )
        if self.receiver not in VALID_AGENTS:
            raise ValueError(
                f"Invalid receiver '{self.receiver}'. Must be one of {sorted(VALID_AGENTS)}."
            )
        if self.intent not in VALID_INTENTS:
            raise ValueError(
                f"Invalid intent '{self.intent}'. Must be one of {sorted(VALID_INTENTS)}."
            )
        if self.sender == self.receiver:
            raise ValueError(
                f"sender and receiver cannot be the same ('{self.sender}')."
            )


class Broker:
    """In-process async A2A message broker with one FIFO queue per agent."""

    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue[Message]] = {
            name: asyncio.Queue() for name in VALID_AGENTS
        }
        self.history: list[Message] = []

    async def send(self, message: Message) -> None:
        """Enqueue a message for its receiver, log it, and record history."""
        if message.receiver not in self._queues:
            raise ValueError(f"Unknown receiver agent '{message.receiver}'.")
        self.history.append(message)
        print(
            f"[A2A Broker] {message.sender} -> {message.receiver} "
            f"intent={message.intent} correlation_id={message.correlation_id}",
            flush=True,
        )
        await self._queues[message.receiver].put(message)

    async def receive(self, agent_name: str) -> Message:
        """Wait for and return the next message for `agent_name`."""
        if agent_name not in self._queues:
            raise ValueError(f"Unknown agent '{agent_name}'.")
        return await self._queues[agent_name].get()
