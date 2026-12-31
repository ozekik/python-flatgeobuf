from __future__ import annotations

from asyncio import StreamReader
from collections.abc import AsyncGenerator, Callable, Generator
from io import BufferedIOBase
from logging import getLogger
from typing import TypeVar

from flatgeobuf.async_http_reader import (
    AsyncHTTPReader,
    AsyncRangeReader,
    ForwardClient,
)
from flatgeobuf.file_reader import FileReader
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.header_meta import HeaderMeta
from flatgeobuf.http_range_client import HttpRangeClient
from flatgeobuf.http_reader import ForwardClient as SyncForwardClient
from flatgeobuf.http_reader import HTTPReader, RangeReader
from flatgeobuf.packedrtree import MultiBounds, Rect

logger = getLogger(__name__)

T = TypeVar("T")
FromFeatureFn = Callable[[Feature, HeaderMeta], T]
HeaderMetaFn = Callable[[HeaderMeta], None]


def deserialize(
    data: BufferedIOBase,
    rect: Rect | MultiBounds | None,
    from_feature: FromFeatureFn[T],
    header_meta_fn: HeaderMetaFn | None = None,
    config=None,
) -> Generator[T, None, None]:
    """Deserialize a FlatGeobuf byte stream one feature at a time."""

    if not hasattr(data, "seekable") or data.seekable():
        reader = FileReader.load(data)
    else:
        reader = RangeReader._open(SyncForwardClient(data))
        rect = None

    logger.debug("opened reader")

    if config is not None:
        reader.config = config
    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    for feature in features:
        yield from_feature(feature, reader.header)


async def deserialize_stream(
    stream: StreamReader,
    from_feature: FromFeatureFn[T],
    header_meta_fn: HeaderMetaFn | None = None,
    config=None,
) -> AsyncGenerator[T, None]:
    """Deserialize a FlatGeobuf async byte stream one feature at a time."""

    reader = await AsyncRangeReader._open(ForwardClient(stream))
    if config is not None:
        reader.config = config
    if header_meta_fn is not None:
        header_meta_fn(reader.header)
    async for feature in reader._scan():
        yield from_feature(feature, reader.header)


async def deserialize_http_async(
    url: str | HttpRangeClient,
    rect: Rect | MultiBounds | None,
    from_feature: FromFeatureFn[T],
    header_meta_fn: HeaderMetaFn | None = None,
    config=None,
) -> AsyncGenerator[T, None]:
    """Deserialize a FlatGeobuf HTTP resource one feature at a time."""

    reader = await AsyncHTTPReader.open(url)

    logger.debug("opened reader")

    if config is not None:
        reader.config = config
    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    async for feature in features:
        yield from_feature(feature, reader.header)


def deserialize_http(
    url: str | HttpRangeClient,
    rect: Rect | MultiBounds | None,
    from_feature: FromFeatureFn[T],
    header_meta_fn: HeaderMetaFn | None = None,
    config=None,
) -> Generator[T, None, None]:
    """Deserialize a FlatGeobuf HTTP resource one feature at a time."""

    reader = HTTPReader.open(url)

    logger.debug("opened reader")

    if config is not None:
        reader.config = config
    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    for feature in features:
        yield from_feature(feature, reader.header)
