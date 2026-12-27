from unittest.mock import Mock

import numpy as np

from flatgeobuf.FlatGeobuf.GeometryType import GeometryType
from flatgeobuf.geojson.geometry import from_geometry


def geometry(kind, xy=(), z=(), ends=(), parts=()):
    geom = Mock()
    geom.Type.return_value = kind
    geom.XyAsNumpy.return_value = np.array(xy)
    geom.ZAsNumpy.return_value = np.array(z) if z else 0
    geom.EndsAsNumpy.return_value = np.array(ends) if ends else 0
    geom.PartsLength.return_value = len(parts)
    geom.Parts.side_effect = parts.__getitem__
    return geom


def test_collection():
    point = geometry(GeometryType.Point, [1, 2], [3])
    line = geometry(GeometryType.LineString, [1, 2, 4, 5], [3, 6])
    collection = geometry(GeometryType.GeometryCollection, parts=[point, line])
    result = from_geometry(collection, GeometryType.Unknown)
    assert result.geometries[0]["coordinates"] == [1, 2, 3]
    assert result.geometries[1]["coordinates"] == [[1, 2, 3], [4, 5, 6]]


def test_multi_polygon():
    ring = [[0, 0], [1, 0], [1, 1], [0, 0]]
    polygon = geometry(GeometryType.Polygon, [v for p in ring for v in p], ends=[4])
    multi = geometry(GeometryType.MultiPolygon, parts=[polygon])
    assert from_geometry(multi, GeometryType.Unknown).coordinates == [[ring]]


def test_parse_parts():
    from geojson import MultiLineString, MultiPolygon
    from flatgeobuf.geojson.geometry import parse_geometry

    ring = [[0, 0], [1, 0], [1, 1], [0, 0]]
    assert parse_geometry(MultiLineString([ring, ring]))["ends"] == [4, 8]
    assert parse_geometry(MultiPolygon([[ring]]))["parts"][0]["xy"] == [
        0,
        0,
        1,
        0,
        1,
        1,
        0,
        0,
    ]
