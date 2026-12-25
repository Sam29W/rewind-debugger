"""M2: Safe value serialization tests."""
from __future__ import annotations

from rewind.serialize import encode


def test_scalar_types():
    assert encode(1) == 1
    assert encode(1.5) == 1.5
    assert encode("hi") == "hi"
    assert encode(True) is True
    assert encode(None) is None


def test_list_tuple_set_dict():
    assert encode([1, 2]) == {"type": "list", "items": [1, 2]}
    assert encode((1, 2)) == {"type": "tuple", "items": [1, 2]}
    assert encode({1, 2}) == {"type": "set", "items": [encode(1), encode(2)]}
    assert encode({"a": 1}) == {"type": "dict", "items": {"a": 1}}


def test_string_truncation():
    long_s = "x" * 300
    assert len(encode(long_s)) == 203


def test_depth_cap():
    nested = [[[[1]]]]
    result = encode(nested)
    # depth 3 is capped: innermost [1] (reached at depth 3) becomes max_depth.
    assert result == {
        "type": "list",
        "items": [
            {
                "type": "list",
                "items": [
                    {"type": "list", "items": [{"type": "list", "name": "max_depth"}]}
                ],
            }
        ],
    }


def test_collection_cap():
    big = list(range(100))
    result = encode(big)
    assert result["type"] == "list"
    assert len(result["items"]) == 50
    assert result["truncated"] is True


def test_self_reference():
    a = [1]
    a.append(a)
    result = encode(a)
    assert result == {
        "type": "list",
        "items": [1, {"type": "list", "name": "circular"}],
    }


def test_self_referencing_dict():
    d = {}
    d["self"] = d
    result = encode(d)
    assert result == {
        "type": "dict",
        "items": {"self": {"type": "dict", "name": "circular"}},
    }


def test_user_repr_never_called():
    class Weird:
        def __repr__(self):
            raise RuntimeError("no repr allowed")

    result = encode(Weird())
    assert result["type"] == "Weird"
    assert "attrs" in result
