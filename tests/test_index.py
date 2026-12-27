from struct import pack

from flatgeobuf.config import Config
from flatgeobuf.packedrtree import PackedRTree, calc_tree_size


def test_tree_size():
    assert calc_tree_size(0, 16) == 0
    assert calc_tree_size(1, 16) == 80
    assert calc_tree_size(2, 0) == 0


def test_disjoint_reads(monkeypatch):
    monkeypatch.setattr(Config.global_instance, "_extra_request_threshold", 0)
    data = b"".join(pack("<4dQ", 0, 0, 1, 1, i) for i in (1, 3, 5, 0, 12, 30, 60))
    tree = PackedRTree(4, 2, (0, 0, 1, 1))
    assert list(tree.stream_search(lambda start, size: data[start : start + size])) == [
        (0, 0, 12),
        (12, 1, 18),
        (30, 2, 30),
        (60, 3, None),
    ]


def test_inconsistent_feature_span():
    from io import BytesIO
    from struct import pack_into

    import pytest

    import flatgeobuf as fgb
    from flatgeobuf.errors import InvalidIndexError

    data = bytearray(
        fgb.dumps(
            [{"geometry": {"type": "Point", "coordinates": [n, n]}} for n in range(2)],
            index_node_size=2,
        )
    )
    tree = 12 + int.from_bytes(data[8:12], "little")
    pack_into("<Q", data, tree + 2 * 40 + 32, 128)
    with pytest.raises(InvalidIndexError, match="size"):
        fgb.load(BytesIO(data), bbox=(-1, -1, 2, 2))
