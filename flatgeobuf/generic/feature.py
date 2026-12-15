from abc import ABCMeta
import json
from struct import Struct
from typing import Any, Callable, Dict, List, Optional, Union
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType

from flatgeobuf.column_meta import ColumnMeta
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.header_meta import HeaderMeta

from flatgeobuf.generic.geometry import ParsedGeometry, SimpleGeometry


class BaseFeature(metaclass=ABCMeta):
    def get_geometry(self) -> Optional[SimpleGeometry]:
        pass

    def get_properties(self) -> Any:
        pass

    def set_properties(self, properties: Dict[str, Union[bool, int, str, Any]]) -> Any:
        pass


CreateFeatureCallable = Callable[
    [SimpleGeometry, Dict[str, Union[bool, int, str, Any]]], BaseFeature
]

IProperties = Dict[str, Union[bool, int, str, Any]]


def from_feature(
    feature: Feature,
    header: HeaderMeta,
    create_geometry: Callable[[ParsedGeometry, GeometryType], SimpleGeometry],
    create_feature: Callable[
        [SimpleGeometry, Dict[str, Union[bool, int, str, Any]]], BaseFeature
    ],
) -> BaseFeature:
    columns = header.columns
    geometry = feature.Geometry()
    if not geometry:
        raise ValueError("Feature has no geometry")
    simple_geometry = create_geometry(geometry, header.geometry_type)
    properties = parse_properties(feature, columns)
    return create_feature(simple_geometry, properties)


_NUMERIC = {
    getattr(ColumnType, name): Struct("<" + fmt)
    for name, fmt in zip(
        (
            "Byte",
            "UByte",
            "Bool",
            "Short",
            "UShort",
            "Int",
            "UInt",
            "Long",
            "ULong",
            "Float",
            "Double",
        ),
        "bB?hHiIqQfd",
        strict=True,
    )
}
_INDEX = Struct("<H")
_LENGTH = Struct("<I")


def parse_properties(
    feature: Feature, columns: list[ColumnMeta] | None = None
) -> dict[str, Any]:
    if not columns or not feature.PropertiesLength():
        return {}
    data = memoryview(feature.PropertiesAsNumpy())
    offset = 0
    properties = {}

    def read(fmt):
        nonlocal offset
        if offset + fmt.size > len(data):
            raise ValueError("Truncated property")
        (value,) = fmt.unpack_from(data, offset)
        offset += fmt.size
        return value

    while offset < len(data):
        index = read(_INDEX)
        if index >= len(columns):
            raise ValueError("Invalid property column index")
        column = columns[index]
        kind = column.type
        if kind in _NUMERIC:
            value = read(_NUMERIC[kind])
        elif kind in (
            ColumnType.String,
            ColumnType.DateTime,
            ColumnType.Json,
            ColumnType.Binary,
        ):
            end = read(_LENGTH)
            end += offset
            if end > len(data):
                raise ValueError("Truncated property value")
            raw = bytes(data[offset:end])
            offset = end
            value = raw if kind == ColumnType.Binary else raw.decode()
            if kind == ColumnType.Json:
                value = json.loads(value)
        else:
            raise ValueError(f"Unknown type {kind}")
        properties[column.name] = value
    return properties
