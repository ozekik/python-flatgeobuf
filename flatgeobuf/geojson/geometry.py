from __future__ import annotations

from itertools import accumulate
from math import isfinite
from numbers import Integral

import numpy as np
import shapely.geometry as sg
from geojson import (
    GeometryCollection,
    LineString,
    MultiLineString,
    MultiPoint,
    MultiPolygon,
    Point,
    Polygon,
)

from flatgeobuf.errors import InvalidGeometryError
from flatgeobuf.FlatGeobuf.Geometry import Geometry
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType
from flatgeobuf.generic.geometry import (
    ParsedGeometry,
    flat,
    to_geometry_type,
)

_EXTRA = ("m", "t", "tm")


def parse_geometry(geometry) -> ParsedGeometry:
    parsed = _parse_geometry(geometry)
    parts = parsed.get("parts") or [parsed]
    for key in _EXTRA:
        values = geometry.get("fgb:" + key)
        if values is None:
            continue
        if key == "tm":
            if any(
                not isinstance(v, Integral) or not 0 <= int(v) < 2**64 for v in values
            ):
                raise InvalidGeometryError("TM requires unsigned 64-bit integers")
        elif not all(map(isfinite, values)):
            raise InvalidGeometryError(f"Non-finite {key} coordinate")
        start = 0
        for part in parts:
            end = start + len(part["xy"]) // 2
            part[key] = values[start:end]
            start = end
        if start != len(values):
            raise InvalidGeometryError(f"Invalid {key} coordinate count")
    return parsed


def _parse_geometry(geometry) -> ParsedGeometry:
    kind = geometry["type"]
    if kind == "GeometryCollection":
        return parse_gc(geometry)
    if kind == "MultiPolygon":
        return {
            "type": GeometryType.MultiPolygon,
            "parts": [
                parse_geometry({"type": "Polygon", "coordinates": polygon})
                for polygon in geometry["coordinates"]
            ],
        }
    if kind not in ("Point", "MultiPoint", "LineString", "MultiLineString", "Polygon"):
        raise InvalidGeometryError(f"Unsupported geometry type {kind}")
    cs = geometry["coordinates"]
    if kind == "Polygon" and any(
        len(ring) < 4 or tuple(ring[0]) != tuple(ring[-1]) for ring in cs
    ):
        raise InvalidGeometryError(
            "Expected closed polygon rings with at least four positions"
        )
    xy, z = [], []
    flat(cs, xy, z)
    if not xy or (z and len(z) * 2 != len(xy)):
        raise InvalidGeometryError("Empty or inconsistent geometry")
    if not all(map(isfinite, xy)) or not all(map(isfinite, z)):
        raise InvalidGeometryError("Non-finite coordinate")
    ends = None
    if kind in ("Polygon", "MultiLineString") and len(cs) > 1:
        ends = list(accumulate(map(len, cs)))
    return {"xy": xy, "z": z or None, "ends": ends, "type": to_geometry_type(kind)}


def parse_gc(geometry: GeometryCollection) -> ParsedGeometry:
    return {
        "type": GeometryType.GeometryCollection,
        "parts": [parse_geometry(part) for part in geometry["geometries"]],
    }


def to_geojson_coordinates(geometry: Geometry, type: int, *, arrays=False):
    xy = geometry.XyAsNumpy()
    if isinstance(xy, int) or not xy.size or xy.size % 2:
        raise InvalidGeometryError("Invalid XY coordinate lengths")
    points = xy.reshape(-1, 2)
    z = geometry.ZAsNumpy()
    if not isinstance(z, int):
        if len(z) != len(points):
            raise InvalidGeometryError("Invalid Z coordinate lengths")
        points = np.column_stack((points, z))
    if type == GeometryType.Point:
        if len(points) != 1:
            raise InvalidGeometryError("Invalid point coordinates")
        return points[0] if arrays else points[0].tolist()
    if type in (GeometryType.MultiPoint, GeometryType.LineString):
        return points if arrays else points.tolist()
    ends = geometry.EndsAsNumpy()
    if isinstance(ends, int) or not ends.size:
        return [(points if arrays else points.tolist())]
    start = 0
    parts = []
    for end in ends.tolist():
        if end <= start or end > len(points):
            raise InvalidGeometryError("Invalid geometry ends")
        parts.append(points[start:end] if arrays else points[start:end].tolist())
        start = end
    if start != len(points):
        raise InvalidGeometryError("Invalid geometry ends")
    return parts


def from_geometry(geometry: Geometry, header_type: int, *, as_shapely=False):
    type = header_type

    if type == GeometryType.Unknown:
        type = geometry.Type()

    if type == GeometryType.GeometryCollection:
        geometries = []

        for i in range(geometry.PartsLength()):
            part = geometry.Parts(i)
            part_type = part.Type()
            geometries.append(from_geometry(part, part_type, as_shapely=as_shapely))

        return (
            sg.GeometryCollection(geometries)
            if as_shapely
            else GeometryCollection(geometries)
        )

    elif type == GeometryType.MultiPolygon:
        geometries = []

        for i in range(geometry.PartsLength()):
            geometries.append(
                from_geometry(
                    geometry.Parts(i), GeometryType.Polygon, as_shapely=as_shapely
                )
            )

        if as_shapely:
            return sg.MultiPolygon(geometries)
        coordinates = [g.coordinates for g in geometries]
    else:
        if type not in _CLASSES:
            raise InvalidGeometryError(f"Unsupported geometry type {type}")
        coordinates = to_geojson_coordinates(geometry, type, arrays=as_shapely)
        if as_shapely:
            for key in _EXTRA:
                length = getattr(geometry, key.capitalize() + "Length")()
                if length and length * 2 != geometry.XyLength():
                    raise InvalidGeometryError(f"Invalid {key} coordinate count")
            if type == GeometryType.Polygon:
                return sg.Polygon(coordinates[0], coordinates[1:])
            return getattr(sg, _CLASSES[type].__name__)(coordinates)

    # The geojson constructor rounds coordinates to six decimal places.
    result = _CLASSES[type]()
    result["coordinates"] = coordinates
    for key in _EXTRA:
        if type == GeometryType.MultiPolygon:
            values = [v for part in geometries for v in part.get("fgb:" + key, ())]
        else:
            array = getattr(geometry, key.capitalize() + "AsNumpy")()
            if not isinstance(array, np.ndarray) or not array.size:
                continue
            if len(array) * 2 != geometry.XyLength():
                raise InvalidGeometryError(f"Invalid {key} coordinate count")
            values = array.tolist()
        if values:
            result["fgb:" + key] = values
    return result


_CLASSES = {
    getattr(GeometryType, cls.__name__): cls
    for cls in (Point, MultiPoint, LineString, MultiLineString, Polygon, MultiPolygon)
}
