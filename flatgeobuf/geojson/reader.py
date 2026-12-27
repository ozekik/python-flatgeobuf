from __future__ import annotations

from collections.abc import Collection
from contextlib import closing, nullcontext
from io import BufferedIOBase
from itertools import islice
from os import PathLike

from geojson import FeatureCollection

from flatgeobuf.bbox_filter import BBoxFilter
from flatgeobuf.config import Config
from flatgeobuf.file_reader import FileReader
from flatgeobuf.generic import HeaderMetaFn
from flatgeobuf.geojson.featurecollection import (
    deserialize,
    deserialize_http,
    deserialize_http_async,
)
from flatgeobuf.header_meta import HeaderMeta
from flatgeobuf.http_range_client import HTTPOptions, HttpRangeClient
from flatgeobuf.http_reader import HTTPReader as RangeReader
from flatgeobuf.packedrtree import Rect

Source = BufferedIOBase | str | PathLike


def _open(source):
    return (
        open(source, "rb")
        if isinstance(source, (str, PathLike))
        else nullcontext(source)
    )


def inspect(file: Source) -> HeaderMeta:
    """Read the header without decoding features."""
    with _open(file) as stream:
        return FileReader.load(stream).header


def inspect_http(url: str, *, options: HTTPOptions | None = None) -> HeaderMeta:
    with closing(HttpRangeClient(url, options)) as client:
        return RangeReader.open(client).header


def load(file: Source, *, bbox: Rect | None = None, **kwargs) -> FeatureCollection:
    return FeatureCollection(list(Reader(file, bbox=bbox, **kwargs)))


async def load_http_async(
    url: str, *, bbox: Rect | None = None, **kwargs
) -> FeatureCollection:
    return FeatureCollection(
        [feature async for feature in HTTPReader(url, bbox=bbox, **kwargs)]
    )


def load_http(url: str, *, bbox: Rect | None = None, **kwargs) -> FeatureCollection:
    return FeatureCollection(list(HTTPReader(url, bbox=bbox, **kwargs)))


class _Query:
    def __init__(
        self,
        *,
        bbox: Rect | None = None,
        header_meta_fn: HeaderMetaFn | None = None,
        columns: Collection[str] | None = None,
        limit: int | None = None,
        predicate: str = "intersects",
        config: Config | None = None,
        bboxes: Collection[Rect] | None = None,
        where=None,
        precision: int | None = None,
        binary: str = "bytes",
    ):
        if limit is not None and (not isinstance(limit, int) or limit < 0):
            raise ValueError("Invalid limit")
        if bboxes is not None:
            if bbox is not None or not bboxes:
                raise ValueError("Specify either bbox or nonempty bboxes")
            bboxes = tuple(bboxes)
            for rect in bboxes:
                BBoxFilter(rect)
            bbox = tuple(
                fn(r[i] for r in bboxes) for i, fn in enumerate((min, min, max, max))
            )
        if binary not in ("bytes", "base64"):
            raise ValueError("Unknown binary encoding")
        self.limit = limit
        self.rect = bbox
        self.header_meta_fn = header_meta_fn
        self.filters = dict(
            columns=columns,
            predicate=predicate,
            config=config,
            bboxes=bboxes,
            where=where,
            precision=precision,
            binary=binary,
        )

    def __iter__(self):
        return self._iterate(False)

    def iter_batches(self, batch_size: int = 65536):
        from flatgeobuf.interop import iter_batches

        return iter_batches(self, batch_size)

    def to_geopandas(self):
        from flatgeobuf.interop import to_geopandas

        return to_geopandas(self)

    def geometries(self):
        """Yield Shapely geometries, including None for null geometries."""
        return self._iterate(True)


class Reader(_Query):
    def __init__(self, file: Source, **kwargs):
        super().__init__(**kwargs)
        self.file = file

    def _iterate(self, as_shapely):
        with _open(self.file) as stream:
            yield from islice(
                deserialize(
                    stream,
                    self.rect,
                    self.header_meta_fn,
                    as_shapely=as_shapely,
                    **self.filters,
                ),
                self.limit,
            )


class HTTPReader(_Query):
    def __init__(self, url: str, *, options: HTTPOptions | None = None, **kwargs):
        super().__init__(**kwargs)
        self.url = url
        self.options = options

    async def __aiter__(self):
        if self.limit == 0:
            return
        with closing(HttpRangeClient(self.url, self.options)) as client:
            count = 0
            async for feature in deserialize_http_async(
                client, self.rect, self.header_meta_fn, **self.filters
            ):
                yield feature
                count += 1
                if count == self.limit:
                    return

    def _iterate(self, as_shapely):
        with closing(HttpRangeClient(self.url, self.options)) as client:
            yield from islice(
                deserialize_http(
                    client,
                    self.rect,
                    self.header_meta_fn,
                    as_shapely=as_shapely,
                    **self.filters,
                ),
                self.limit,
            )
