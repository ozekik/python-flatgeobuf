from __future__ import annotations

from asyncio import StreamReader
from collections.abc import AsyncGenerator, Callable, Generator
from io import BufferedIOBase
from logging import getLogger
from typing import Any

from flatgeobuf.async_http_reader import AsyncHTTPReader
from flatgeobuf.file_reader import FileReader
from flatgeobuf.FlatGeobuf.Feature import Feature
from flatgeobuf.generic.feature import BaseFeature
from flatgeobuf.header_meta import HeaderMeta
from flatgeobuf.http_range_client import HttpRangeClient
from flatgeobuf.http_reader import HTTPReader
from flatgeobuf.packedrtree import Rect

logger = getLogger(__name__)

FromFeatureFn = Callable[[Feature, HeaderMeta], BaseFeature]
HeaderMetaFn = Callable[[HeaderMeta], None]


def deserialize(
    data: BufferedIOBase,
    rect: Rect | None,
    from_feature: FromFeatureFn,
    header_meta_fn: HeaderMetaFn | None = None,
) -> Generator[Any, None, None]:
    """Deserialize a FlatGeobuf byte stream to a list of BaseFeature."""

    reader = FileReader.load(data)

    logger.debug("opened reader")

    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    for feature in features:
        yield from_feature(feature, reader.header)


async def deserialize_stream(
    stream: StreamReader,
    from_feature: FromFeatureFn,
    header_meta_fn: HeaderMetaFn | None = None,
) -> AsyncGenerator[Any, None]:
    """Deserialize a FlatGeobuf async byte stream to a list of BaseFeature."""

    raise NotImplementedError()


async def deserialize_http_async(
    url: str | HttpRangeClient,
    rect: Rect | None,
    from_feature: FromFeatureFn,
    header_meta_fn: HeaderMetaFn | None = None,
) -> AsyncGenerator[Any, None]:
    """Deserialize a FlatGeobuf HTTP resource to a list of BaseFeature."""

    reader = await AsyncHTTPReader.open(url)

    logger.debug("opened reader")

    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    async for feature in features:
        yield from_feature(feature, reader.header)


def deserialize_http(
    url: str | HttpRangeClient,
    rect: Rect | None,
    from_feature: FromFeatureFn,
    header_meta_fn: HeaderMetaFn | None = None,
) -> Generator[Any, None, None]:
    """Deserialize a FlatGeobuf HTTP resource to a list of BaseFeature."""

    reader = HTTPReader.open(url)

    logger.debug("opened reader")

    if header_meta_fn is not None:
        header_meta_fn(reader.header)

    features = reader._scan() if rect is None else reader.select_bbox(rect)

    for feature in features:
        yield from_feature(feature, reader.header)
