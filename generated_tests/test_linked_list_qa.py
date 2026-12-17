import importlib.util
import os
import pathlib

DEFAULT_MODULE = pathlib.Path(__file__).resolve().parent.parent / "project_files" / 'linked_list.py'
MODULE_PATH = pathlib.Path(os.environ.get("QA_TARGET_MODULE", str(DEFAULT_MODULE)))


def _load_mod():
    spec = importlib.util.spec_from_file_location('linked_list_under_test', MODULE_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_append_and_to_list():
    mod = _load_mod()
    ll = mod.LinkedList()
    assert ll.to_list() == []
    ll.append(10)
    ll.append(20)
    ll.append(30)
    assert ll.to_list() == [10, 20, 30]


def test_search_present_and_absent():
    mod = _load_mod()
    ll = mod.LinkedList()
    assert ll.search(10) is False
    for val in (1, 2, 3):
        ll.append(val)
    assert ll.search(1) is True
    assert ll.search(2) is True
    assert ll.search(3) is True
    assert ll.search(99) is False


def test_delete_head_middle_tail_and_missing():
    mod = _load_mod()
    ll = mod.LinkedList()
    for val in (10, 20, 30, 40):
        ll.append(val)

    assert ll.delete(10) is True
    assert ll.to_list() == [20, 30, 40]

    assert ll.delete(30) is True
    assert ll.to_list() == [20, 40]

    assert ll.delete(40) is True
    assert ll.to_list() == [20]

    assert ll.delete(999) is False
    assert ll.to_list() == [20]

    assert ll.delete(20) is True
    assert ll.to_list() == []


def test_to_list_returns_fresh_list():
    mod = _load_mod()
    ll = mod.LinkedList()
    ll.append("a")
    ll.append("b")
    out = ll.to_list()
    out.append("c")
    assert ll.to_list() == ["a", "b"]
