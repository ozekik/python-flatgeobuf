from __future__ import annotations

from asyncio import StreamReader
from collections.abc import AsyncGenerator, Generator
from io import BufferedIOBase

from flatgeobuf.FlatGeobuf.ColumnType import ColumnType
from flatgeobuf.FlatGeobuf.GeometryType import GeometryType
from flatgeobuf.generic.feature import BaseFeature
from flatgeobuf.generic.featurecollection import (
    FromFeatureFn,
    HeaderMetaFn,  # noqa: F401
    deserialize_http,
    deserialize_stream,
)
from flatgeobuf.generic.featurecollection import deserialize as deserialize_buffer
from flatgeobuf.packedrtree import Rect


def deserialize(
    input: BufferedIOBase | StreamReader | str,
    from_feature: FromFeatureFn,
    rect: Rect | None = None,
) -> Generator[BaseFeature, None, None] | AsyncGenerator[BaseFeature, None]:
    if isinstance(input, BufferedIOBase):
        return deserialize_buffer(input, rect, from_feature)
    elif isinstance(input, StreamReader):
        return deserialize_stream(input, from_feature)
    else:
        return deserialize_http(input, rect, from_feature)


__all__ = [
    "GeometryType",
    "ColumnType",
    "deserialize",
]
