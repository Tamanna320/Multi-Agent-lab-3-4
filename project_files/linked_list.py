"""
linked_list.py
==============
Singly linked list implementation supporting append, delete, search, and to_list.
"""

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Node:
    """A single node in a singly linked list."""

    value: Any
    next: Optional["Node"] = None


class LinkedList:
    """Singly linked list with append, delete, search, and to_list operations."""

    def __init__(self) -> None:
        self.head: Optional[Node] = None

    def append(self, value: Any) -> None:
        """Append a new value to the end of the list."""
        new_node = Node(value=value)
        if self.head is None:
            self.head = new_node
            return
        current = self.head
        while current.next is not None:
            current = current.next
        current.next = new_node

    def delete(self, value: Any) -> bool:
        """Remove the first node matching `value`. Return True if deleted, else False."""
        if self.head is None:
            return False
        if self.head.value == value:
            self.head = self.head.next
            return True
        current = self.head
        while current.next is not None:
            if current.next.value == value:
                current.next = current.next.next
                return True
            current = current.next
        return False

    def search(self, value: Any) -> bool:
        """Return True if `value` exists in the list, otherwise False."""
        current = self.head
        while current is not None:
            if current.value == value:
                return True
            current = current.next
        return False

    def to_list(self) -> list[Any]:
        """Return all node values in traversal order as a Python list."""
        result: list[Any] = []
        current = self.head
        while current is not None:
            result.append(current.value)
            current = current.next
        return result
