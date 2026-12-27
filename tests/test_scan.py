from io import BytesIO
from struct import pack

import flatbuffers
import pytest

from flatgeobuf import load
from flatgeobuf.constants import magicbytes
from flatgeobuf.FlatGeobuf import Feature, Geometry, Header
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType


def dataset(count=0, indexed=False, points=()):
    b = flatbuffers.Builder(128)
    Header.Start(b)
    Header.AddFeaturesCount(b, count)
    Header.AddGeometryType(b, GeometryType.Point)
    Header.AddIndexNodeSize(b, 16 if indexed else 0)
    b.FinishSizePrefixed(Header.End(b))
    data = magicbytes + b.Output()
    if indexed and count == 1:
        data += pack("<4dQ", 1, 1, 1, 1, 1) + pack("<4dQ", 1, 1, 1, 1, 0)
    for x in points:
        b = flatbuffers.Builder(128)
        Geometry.StartXyVector(b, 2)
        b.PrependFloat64(x)
        b.PrependFloat64(x)
        xy = b.EndVector()
        Geometry.Start(b)
        Geometry.AddXy(b, xy)
        geom = Geometry.End(b)
        Feature.Start(b)
        Feature.AddGeometry(b, geom)
        b.FinishSizePrefixed(Feature.End(b))
        data += b.Output()
    return data


@pytest.mark.parametrize("indexed", [True, False])
def test_empty_and_single(indexed):
    assert not load(BytesIO(dataset(indexed=indexed))).features
    assert len(load(BytesIO(dataset(1, indexed, [1]))).features) == 1


@pytest.mark.parametrize("count", [0, 2])
def test_scan(count):
    data = dataset(count, points=[1, 5])
    assert len(load(BytesIO(data)).features) == 2
    result = load(BytesIO(data), bbox=(0, 0, 2, 2))
    assert [f.geometry.coordinates for f in result.features] == [[1, 1]]
    with pytest.raises(ValueError):
        load(BytesIO(data[:-1]))


@pytest.mark.parametrize("patch", [0, 1, 255])
def test_patch_level(patch):
    data = dataset()
    assert not load(BytesIO(data[:7] + bytes([patch]) + data[8:])).features


@pytest.mark.parametrize("prefix", [b"fgb\x04fgb", b"fgb\x03xxx"])
def test_invalid_magic(prefix):
    with pytest.raises(ValueError, match="Not a FlatGeobuf"):
        load(BytesIO(prefix + dataset()[7:]))


def test_precision():
    x = 1.0000004
    result = load(BytesIO(dataset(points=[x])), bbox=(1.0000003, 1, 2, 2))
    assert result.features[0].geometry.coordinates == [x, x]


@pytest.mark.parametrize("bbox", [[], (2, 2, 0, 0), (0, 0, float("nan"), 1)])
@pytest.mark.parametrize("indexed", [True, False])
def test_bad_bbox(bbox, indexed):
    with pytest.raises(ValueError, match="bbox"):
        load(BytesIO(dataset(1, indexed, [1])), bbox=bbox)


def test_first_feature_read_ahead(monkeypatch):
    from pathlib import Path

    from flatgeobuf import Reader, http_reader

    class Trace(BytesIO):
        def read(self, size):
            sizes.append(size)
            return super().read(size)

    data = Path("tests/data/countries.fgb").read_bytes()
    sizes = []
    first = next(iter(Reader(Trace(data))))
    assert sum(sizes) <= 16384 + 65536
    sizes.clear()
    monkeypatch.setattr(http_reader, "MAX_BATCH_FEATURES", 2)
    reader = Reader(Trace(data), bbox=(-180, -90, 180, 90))
    assert next(iter(reader)) == first
    assert sum(sizes) < len(data)
    assert list(reader) == list(Reader(BytesIO(data)))


def test_project_and_inspect():
    from pathlib import Path

    from flatgeobuf import Reader, inspect

    path = Path("tests/data/countries.fgb")
    assert inspect(path).features_count == 179
    features = load(path, columns=["id"], limit=2).features
    assert len(features) == 2
    assert list(features[0].properties) == ["id"]
    assert not next(iter(Reader(path, columns=[]))).properties
    assert len(list(Reader(path, limit=2).geometries())) == 2


@pytest.mark.parametrize("indexed", [False, True])
def test_stream(indexed):
    import asyncio

    from flatgeobuf import deserialize_stream

    data = dataset(1, indexed, [1])

    class Pipe(BytesIO):
        def seekable(self):
            return False

        def read(self, n):
            return super().read(min(n, 3))

    assert load(Pipe(data)) == load(BytesIO(data))
    assert not load(Pipe(data), bbox=(2, 2, 4, 4)).features

    async def run(raw):
        stream = asyncio.StreamReader()
        stream.feed_data(raw)
        stream.feed_eof()
        return [f async for f in deserialize_stream(stream)]

    assert asyncio.run(run(data)) == load(BytesIO(data)).features
    with pytest.raises(ValueError):
        asyncio.run(run(data[:-1]))
