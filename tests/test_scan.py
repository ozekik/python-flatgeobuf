from io import BytesIO
from struct import pack

import flatbuffers
import pytest

from flatgeobuf import load
from flatgeobuf.FlatGeobuf import Header, Feature, Geometry
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType
from flatgeobuf.constants import magicbytes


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
