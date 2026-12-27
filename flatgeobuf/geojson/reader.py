from __future__ import annotations

from contextlib import closing
from io import BufferedIOBase

from geojson import FeatureCollection

from flatgeobuf.generic import HeaderMetaFn
from flatgeobuf.geojson.featurecollection import (
    deserialize,
    deserialize_http,
    deserialize_http_async,
)
from flatgeobuf.http_range_client import HTTPOptions, HttpRangeClient
from flatgeobuf.packedrtree import Rect


def load(file: BufferedIOBase, *, bbox: Rect | None = None) -> FeatureCollection:
    reader = Reader(file, bbox=bbox)
    features = list(reader)
    return FeatureCollection(features)


async def load_http_async(
    url: str, *, options: HTTPOptions | None = None, bbox: Rect | None = None
) -> FeatureCollection:
    reader = HTTPReader(url, bbox=bbox, options=options)
    features = [feature async for feature in reader]
    return FeatureCollection(features)


def load_http(
    url: str, *, options: HTTPOptions | None = None, bbox: Rect | None = None
) -> FeatureCollection:
    reader = HTTPReader(url, bbox=bbox, options=options)
    features = [feature for feature in reader]
    return FeatureCollection(features)


class Reader:
    def __init__(
        self,
        file: BufferedIOBase,
        *,
        bbox: Rect | None = None,
        header_meta_fn: HeaderMetaFn | None = None,
    ):
        self.file = file
        self.rect = bbox
        self.header_meta_fn = header_meta_fn

    def __iter__(self):
        yield from deserialize(self.file, self.rect, self.header_meta_fn)


class HTTPReader:
    def __init__(
        self,
        url: str,
        *,
        options: HTTPOptions | None = None,
        bbox: Rect | None = None,
        header_meta_fn: HeaderMetaFn | None = None,
    ):
        self.url = url
        self.options = options
        self.rect = bbox
        self.header_meta_fn = header_meta_fn

    async def __aiter__(self):
        with closing(HttpRangeClient(self.url, self.options)) as client:
            async for feature in deserialize_http_async(
                client, self.rect, self.header_meta_fn
            ):
                yield feature

    def __iter__(self):
        with closing(HttpRangeClient(self.url, self.options)) as client:
            yield from deserialize_http(client, self.rect, self.header_meta_fn)
