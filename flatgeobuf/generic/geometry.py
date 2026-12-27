from __future__ import annotations

from abc import ABCMeta, abstractmethod
from collections.abc import Callable
from typing import TypedDict, cast

from flatgeobuf.FlatGeobuf.Geometry import Geometry
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType


class ParsedGeometry(TypedDict, total=False):
    xy: list[float] | None
    z: list[float] | None
    m: list[float]
    t: list[float]
    tm: list[int]
    ends: list[int] | None
    parts: list[ParsedGeometry] | None
    type: GeometryType | None


class SimpleGeometry(metaclass=ABCMeta):
    @abstractmethod
    def get_flat_coordinates(self) -> list[float]:
        pass

    @abstractmethod
    def get_type(self) -> str:
        pass


class BasePolygon(SimpleGeometry):
    @abstractmethod
    def get_ends(self) -> list[int]:
        pass


class BaseMultiLineString(SimpleGeometry):
    @abstractmethod
    def get_ends(self) -> list[int]:
        pass


class BaseMultiPolygon(SimpleGeometry):
    @abstractmethod
    def get_endss(self) -> list[list[int]]:
        pass

    @abstractmethod
    def get_polygons(self) -> list[BasePolygon]:
        pass


CreateGeometryCallable = Callable[
    [Geometry | None, GeometryType], SimpleGeometry | None
]


def build_geometry(builder, parsed_geometry: ParsedGeometry) -> int:
    import numpy as np

    from flatgeobuf.FlatGeobuf import Geometry as table

    parts = [
        build_geometry(builder, part) for part in parsed_geometry.get("parts") or []
    ]
    if parts:
        table.StartPartsVector(builder, len(parts))
        for part in reversed(parts):
            builder.PrependUOffsetTRelative(part)
        vector = builder.EndVector()
    arrays = []
    for key, dtype, add in (
        ("xy", "<f8", table.AddXy),
        ("z", "<f8", table.AddZ),
        ("m", "<f8", table.AddM),
        ("t", "<f8", table.AddT),
        ("tm", "<u8", table.AddTm),
        ("ends", "<u4", table.AddEnds),
    ):
        values = parsed_geometry.get(key)
        if values:
            arrays.append(
                (add, builder.CreateNumpyVector(np.asarray(values, dtype=dtype)))
            )
    table.Start(builder)
    table.AddType(builder, parsed_geometry["type"])
    if parts:
        table.AddParts(builder, vector)
    for add, offset in arrays:
        add(builder, offset)
    return table.End(builder)


def flat(
    a: list[list[float] | float], xy: list[float], z: list[float]
) -> list[float] | None:
    if len(a) == 0:
        return None

    if isinstance(a[0], (list, tuple)):
        for sa in a:
            flat(sa, xy, z)
    else:
        if len(a) == 2:
            xy.extend(a)
        elif len(a) == 3:
            xy.extend(a[:2])
            z.append(a[2])
        else:
            raise ValueError("Expected XY or XYZ coordinates")


def parse_geometry(
    geometry: SimpleGeometry, header_geom_type: GeometryType
) -> ParsedGeometry:
    xy = None
    ends = None
    parts = None

    type = header_geom_type
    if type == GeometryType.Unknown:
        type = to_geometry_type(geometry.get_type())

    if type == GeometryType.MultiLineString:
        if hasattr(geometry, "get_flat_coordinates"):
            xy = geometry.get_flat_coordinates()
        mls_ends = cast(BaseMultiLineString, geometry).get_ends()
        if len(mls_ends) > 1:
            ends = [e >> 1 for e in mls_ends]
    elif type == GeometryType.Polygon:
        if hasattr(geometry, "get_flat_coordinates"):
            xy = geometry.get_flat_coordinates()
        p_ends = cast(BasePolygon, geometry).get_ends()
        if len(p_ends) > 1:
            ends = [e >> 1 for e in p_ends]
    elif type == GeometryType.MultiPolygon:
        mp = cast(BaseMultiPolygon, geometry)
        parts = [parse_geometry(p, GeometryType.Polygon) for p in mp.get_polygons()]
    else:
        if hasattr(geometry, "get_flat_coordinates"):
            xy = geometry.get_flat_coordinates()

    parsed_geometry: ParsedGeometry = {
        "xy": xy,
        "ends": ends,
        "type": type,
        "parts": parts,
    }

    return parsed_geometry


def pair_flat_coordinates(
    xy: list[float], z: list[float] | None = None
) -> list[list[float]]:
    new_array = []
    for i in range(0, len(xy), 2):
        a = [xy[i], xy[i + 1]]
        if z:
            a.append(z[i >> 1])
        new_array.append(a)
    return new_array


def to_geometry_type(name: str | None) -> GeometryType:
    if not name:
        return GeometryType.Unknown
    return getattr(GeometryType, name)
