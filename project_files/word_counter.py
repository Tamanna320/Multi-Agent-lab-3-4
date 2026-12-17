"""word_counter.py
===============
Counts word frequencies in a given text string.

Words are defined as contiguous ASCII letters/digits with an optional internal
apostrophe segment (for example, "don't"). Matching is case-insensitive.
"""

from __future__ import annotations

import re
from collections import Counter


_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?")


def count_words(text: str) -> dict[str, int]:
    """Count the frequency of each word in the input text.

    Parameters
    ----------
    text:
        A string of natural language text.

    Returns
    -------
    dict[str, int]
        Mapping of lowercased word to frequency count. Only ASCII
        alphanumeric tokens, optionally containing one apostrophe segment,
        are counted. Punctuation-only tokens are ignored.

    Examples
    --------
    >>> count_words("The cat sat on the mat.")
    {'the': 2, 'cat': 1, 'sat': 1, 'on': 1, 'mat': 1}
    >>> count_words("")
    {}
    """
    if not text:
        return {}

    words = _WORD_RE.findall(text.lower())
    return dict(Counter(words))


def top_n_words(counts: dict[str, int], n: int) -> dict[str, int]:
    """Return the n most frequent words from a frequency count dict.

    Parameters
    ----------
    counts:
        Output of count_words().
    n:
        Number of top words to return. If n is zero or negative, an empty
        dict is returned.

    Returns
    -------
    dict[str, int]
        The n most frequent words, sorted by descending count and then
        alphabetically for ties.

    Examples
    --------
    >>> top_n_words({'the': 3, 'cat': 2, 'sat': 1}, 2)
    {'the': 3, 'cat': 2}
    >>> top_n_words({'b': 2, 'a': 2, 'c': 1}, 2)
    {'a': 2, 'b': 2}
    """
    if n <= 0 or not counts:
        return {}

    sorted_words = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return dict(sorted_words[:n])