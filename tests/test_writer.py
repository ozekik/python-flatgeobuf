from io import BytesIO

import pytest

import flatgeobuf as fgb
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType


@pytest.mark.parametrize("size", [0, 2, 16, 256])
def test_roundtrip(tmp_path, size):
    path = tmp_path / "countries.fgb"
    original = fgb.load("tests/data/countries.fgb")
    fgb.dump(original, path, index_node_size=size, name="world", epsg=4326)
    assert fgb.load(path) == original
    header = fgb.inspect(path)
    assert header.name == "world" and header.crs.code == 4326
    assert header.index_node_size == size
    bbox = (-26.5699, 63.1191, -12.1087, 67.0137)
    assert [f.properties["id"] for f in fgb.Reader(path, bbox=bbox)] == ["ISL"]


def test_properties_and_z():
    props = {
        "bool": True,
        "int": 2**45,
        "float": 1.25,
        "string": "東京",
        "json": [1],
        "bytes": b"abc",
    }
    geometry = {"type": "Point", "coordinates": [1.123456789, 2, 3]}
    data = fgb.dumps([dict(properties=props, geometry=geometry)], index_node_size=2)
    result = fgb.load(BytesIO(data), bbox=(1, 1, 2, 3)).features[0]
    assert result.geometry == geometry
    assert result.properties == props


@pytest.mark.parametrize(
    "values, kind",
    [
        ([7, 2**63, 2**64 - 1], ColumnType.ULong),
        ([2**64 - 1, 0], ColumnType.ULong),
        ([-(2**63), 2**63 - 1], ColumnType.Long),
        ([2**63, "unknown"], ColumnType.Json),
        ([-1, 2**63, "unknown"], ColumnType.Json),
    ],
)
def test_integer_column_roundtrip(values, kind):
    data = fgb.dumps([{"properties": {"cell_id": v}} for v in values])
    assert fgb.inspect(BytesIO(data)).columns[0].type == kind
    result = fgb.load(BytesIO(data))
    assert [f.properties["cell_id"] for f in result.features] == values


@pytest.mark.parametrize("values", [[-1, 2**63], [2**63, -1], [2**64], [-(2**63) - 1]])
def test_integer_column_overflow(values):
    with pytest.raises(OverflowError, match="cell_id.*64-bit"):
        fgb.dumps([{"properties": {"cell_id": v}} for v in values])


def test_empty_and_null():
    assert not fgb.load(BytesIO(fgb.dumps([]))).features
    assert (
        fgb.load(BytesIO(fgb.dumps([{"geometry": None}]))).features[0].geometry is None
    )
    with pytest.raises(ValueError, match="null"):
        fgb.dumps([{"geometry": None}], index_node_size=2)


def test_advanced_query():
    features = [
        dict(
            geometry={"type": "Point", "coordinates": [i + 0.123456789, 0]},
            properties={"i": i, "blob": b"abc"},
        )
        for i in range(5)
    ]
    data = fgb.dumps(features, index_node_size=2)
    options = dict(
        bboxes=[(0, -1, 1, 1), (3, -1, 5, 1), (4, -1, 6, 1)],
        where=lambda p: p["i"] % 2 == 0,
        precision=2,
        columns=["blob"],
        binary="base64",
    )
    result = fgb.load(BytesIO(data), **options)
    assert [f.geometry.coordinates[0] for f in result.features] == [0.12, 4.12]
    assert result.features[0].properties == {"blob": "YWJj"}
    assert [g.x for g in fgb.Reader(BytesIO(data), **options).geometries()] == [
        0.12,
        4.12,
    ]


def test_bbox_predicate():
    geometry = {"type": "LineString", "coordinates": [[0, 0], [2, 2]]}
    data = fgb.dumps([{"geometry": geometry}])
    rect = (0, 1, 0.5, 2)
    assert not fgb.load(BytesIO(data), bbox=rect).features
    assert fgb.load(BytesIO(data), bbox=rect, predicate="bbox").features


def test_extra_dimensions():
    geometry = {
        "type": "MultiPolygon",
        "coordinates": [[[[0, 0], [1, 0], [1, 1], [0, 0]]]],
        "fgb:m": [1, 2, 3, 1],
        "fgb:t": [2, 3, 4, 2],
        "fgb:tm": [2**64 - 1, 5, 6, 2**64 - 1],
    }
    data = fgb.dumps([{"geometry": geometry}])
    header = fgb.inspect(BytesIO(data))
    assert header.has_m and header.has_t and header.has_tm
    assert fgb.load(BytesIO(data)).features[0].geometry == geometry


def test_nested_collection():
    point = {"type": "Point", "coordinates": [2.00000001, 3]}
    nested = {"type": "GeometryCollection", "geometries": [point]}
    geometry = {"type": "GeometryCollection", "geometries": [nested, point]}
    data = fgb.dumps([{"geometry": geometry}])
    assert fgb.load(BytesIO(data)).features[0].geometry == geometry


def test_invalid_coordinates():
    point = {"type": "Point", "coordinates": [1, 2]}
    for geometry in (
        {"type": "LineString", "coordinates": [[0, 0], [float("nan"), 1], [2, 2]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 1]]]},
        dict(point, coordinates=[1, 2, float("inf")]),
        *({**point, "fgb:tm": [v]} for v in (-1, 1.9, 2**64)),
    ):
        with pytest.raises(ValueError):
            fgb.dumps([{"geometry": geometry}])


def test_streaming_schema():
    def rows():
        props = {"label": None}
        for i in range(3):
            props["id"] = i
            yield {"properties": props}

    for schema in (None, {"id": "Long", "label": "String"}):
        stream = BytesIO(fgb.dumps(rows(), schema=schema))
        assert [f.properties["id"] for f in fgb.Reader(stream)] == [0, 1, 2]
        if schema:
            assert [c.name for c in fgb.inspect(stream).columns] == list(schema)


def test_overwrite_stream(monkeypatch):
    stream = BytesIO(fgb.dumps([{"geometry": None}]))
    monkeypatch.setattr(fgb.writer, "MAX_HEADER_BYTES", len(fgb.dumps([])) - 12)
    with pytest.raises(ValueError, match="header size"):
        fgb.dump([], stream, name="too long" * 10)
    fgb.dump([], stream)
    assert stream.getvalue() == fgb.dumps([])


def test_hilbert_sort():
    rows = [
        {
            "geometry": {"type": "Point", "coordinates": [x, y]},
            "properties": {"id": "x" * i},
        }
        for i, (x, y) in enumerate([(1, 1), (0, 0), (1, 0), (0, 1)], 1)
    ]
    data = BytesIO(fgb.dumps(rows, index_node_size=2, hilbert_sort=True))
    assert [len(f.properties["id"]) for f in fgb.Reader(data)] == [2, 4, 1, 3]
    boxes = [(-1, -1, 0.1, 0.1), (0.9, 0.9, 2, 2)]
    for source in (data, BytesIO(fgb.dumps(rows))):
        assert sorted(
            len(f.properties["id"]) for f in fgb.Reader(source, bboxes=boxes)
        ) == [1, 2]
