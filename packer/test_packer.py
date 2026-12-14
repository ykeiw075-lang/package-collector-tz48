import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from packer import pack_v1


def test_a():
    r = pack_v1([6, 7, 4, 3])
    assert r["ok"] is True, r
    assert r["sizes"] == [6, 7, 7], r


def test_b():
    r = pack_v1([10, 10])
    assert r["ok"] is True
    assert r["sizes"] == [10, 10]


def test_c():
    r = pack_v1([2, 0])
    assert r["ok"] is False
    assert "размер" in r["reason"].lower()


def test_over_limit():
    r = pack_v1([6, 11])
    assert r["ok"] is False
    assert "лимит" in r["reason"].lower()


def test_single():
    r = pack_v1([7])
    assert r["sizes"] == [7]