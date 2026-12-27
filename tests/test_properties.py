from struct import pack
from types import SimpleNamespace

import pytest

from flatgeobuf.generic.feature import ColumnType, parse_properties


def decode(kind, data):
    feature = SimpleNamespace(
        PropertiesLength=lambda: len(data),
        PropertiesAsNumpy=lambda: data or 0,
        ColumnsLength=lambda: 0,
    )
    return parse_properties(feature, [SimpleNamespace(type=kind, name="x")])


@pytest.mark.parametrize(
    "kind,fmt,value",
    [
        ("Bool", "?", True),
        ("Byte", "b", -128),
        ("UByte", "B", 255),
        ("Short", "h", -123),
        ("UShort", "H", 65535),
        ("Int", "i", -42),
        ("UInt", "I", 2**32 - 1),
        ("Long", "q", -(2**63)),
        ("ULong", "Q", 2**64 - 1),
        ("Float", "f", 1.5),
        ("Double", "d", -0.125),
    ],
)
def test_numeric(kind, fmt, value):
    assert decode(getattr(ColumnType, kind), pack("<H" + fmt, 0, value)) == {"x": value}


@pytest.mark.parametrize(
    "kind,raw,value",
    [
        (ColumnType.String, "雪".encode(), "雪"),
        (ColumnType.DateTime, b"2020", "2020"),
        (ColumnType.Json, b"[1]", [1]),
        (ColumnType.Binary, b"\xff", b"\xff"),
    ],
)
def test_variable(kind, raw, value):
    assert decode(kind, pack("<HI", 0, len(raw)) + raw) == {"x": value}


def test_missing():
    assert decode(ColumnType.Int, b"") == {}


@pytest.mark.parametrize("data", [b"\0", b"\1\0", b"\0\0", pack("<HI", 0, 3)])
def test_invalid(data):
    with pytest.raises(ValueError):
        decode(ColumnType.String, data)
