import importlib.util
import os
import pathlib

DEFAULT_MODULE = pathlib.Path(__file__).resolve().parent.parent / "project_files" / 'word_counter.py'
MODULE_PATH = pathlib.Path(os.environ.get("QA_TARGET_MODULE", str(DEFAULT_MODULE)))


def _load_mod():
    spec = importlib.util.spec_from_file_location('word_counter_under_test', MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_count_words_case_insensitive_and_strips_punctuation():
    mod = _load_mod()
    result = mod.count_words("The cat sat on the mat.")
    assert result == {"the": 2, "cat": 1, "sat": 1, "on": 1, "mat": 1}, (
        f"Expected lowercase, punctuation-free counts, got {result!r}"
    )


def test_count_words_mixed_punctuation():
    mod = _load_mod()
    result = mod.count_words("Hello, world! Hello? (World)")
    assert result == {"hello": 2, "world": 2}, (
        f"Punctuation and case must be normalized, got {result!r}"
    )


def test_count_words_empty_and_punctuation_only():
    mod = _load_mod()
    assert mod.count_words("") == {}
    assert mod.count_words("... !!! ---") == {}


def test_top_n_words_descending_order():
    mod = _load_mod()
    counts = {"sat": 1, "the": 3, "cat": 2}
    top2 = mod.top_n_words(counts, 2)
    assert list(top2.items()) == [("the", 3), ("cat", 2)], (
        f"Expected top 2 descending [('the', 3), ('cat', 2)], got {list(top2.items())!r}"
    )


def test_top_n_words_zero_returns_empty():
    mod = _load_mod()
    assert mod.top_n_words({"a": 5, "b": 2}, 0) == {}
