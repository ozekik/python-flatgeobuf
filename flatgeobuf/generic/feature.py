import json
from abc import ABCMeta
from collections.abc import Callable
from struct import Struct
from typing import Any

from flatgeobuf.column_meta import ColumnMeta
from flatgeobuf.errors import InvalidFeatureError
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType
from flatgeobuf.generic.geometry import ParsedGeometry, SimpleGeometry
from flatgeobuf.header_meta import HeaderMeta, read_columns


class BaseFeature(metaclass=ABCMeta):
    def get_geometry(self) -> SimpleGeometry | None:
        pass

    def get_properties(self) -> Any:
        pass

    def set_properties(self, properties: dict[str, Any]) -> Any:
        pass


CreateFeatureCallable = Callable[[SimpleGeometry, dict[str, Any]], BaseFeature]

IProperties = dict[str, Any]


def from_feature(
    feature: Feature,
    header: HeaderMeta,
    create_geometry: Callable[[ParsedGeometry, GeometryType], SimpleGeometry],
    create_feature: Callable[[SimpleGeometry, dict[str, Any]], BaseFeature],
) -> BaseFeature:
    columns = header.columns
    geometry = feature.Geometry()
    if not geometry:
        raise InvalidFeatureError("Feature has no geometry")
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
    feature: Feature,
    columns: list[ColumnMeta] | None = None,
    selected: frozenset[str] | None = None,
) -> dict[str, Any]:
    if selected == frozenset() or not feature.PropertiesLength():
        return {}
    if feature.ColumnsLength():
        columns = read_columns(feature)
    if not columns:
        return {}
    data = memoryview(feature.PropertiesAsNumpy())
    offset = 0
    properties = {}

    def read(fmt):
        nonlocal offset
        if offset + fmt.size > len(data):
            raise InvalidFeatureError("Truncated property")
        (value,) = fmt.unpack_from(data, offset)
        offset += fmt.size
        return value

    while offset < len(data):
        index = read(_INDEX)
        if index >= len(columns):
            raise InvalidFeatureError("Invalid property column index")
        column = columns[index]
        include = selected is None or column.name in selected
        kind = column.type
        if kind in _NUMERIC:
            if not include:
                offset += _NUMERIC[kind].size
                if offset > len(data):
                    raise InvalidFeatureError("Truncated property")
                continue
            value = read(_NUMERIC[kind])
        elif kind in (
            ColumnType.String,
            ColumnType.DateTime,
            ColumnType.Json,
            ColumnType.Binary,
        ):
            length = read(_LENGTH)
            end = offset + length
            if end > len(data):
                raise InvalidFeatureError("Truncated property value")
            if not include:
                offset = end
                continue
            raw = bytes(data[offset:end])
            offset = end
            value = raw if kind == ColumnType.Binary else raw.decode()
            if kind == ColumnType.Json:
                value = json.loads(value)
        else:
            raise InvalidFeatureError(f"Unknown type {kind}")
        properties[column.name] = value
    return properties
