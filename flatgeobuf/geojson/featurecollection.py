from __future__ import annotations

from functools import partial

from flatgeobuf.bbox_filter import BBoxFilter
from flatgeobuf.generic import featurecollection as generic
from flatgeobuf.geojson.feature import SKIP, from_feature
from flatgeobuf.packedrtree import MultiBounds


def converter(
    rect,
    columns=None,
    predicate="intersects",
    as_shapely=False,
    as_row=False,
    where=None,
    precision=None,
    binary="bytes",
):
    if predicate not in ("intersects", "bbox"):
        raise ValueError("Unknown spatial predicate")
    if isinstance(columns, str):
        raise TypeError("columns must be a collection of names")
    boxes = (
        rect.boxes
        if isinstance(rect, MultiBounds)
        else (() if rect is None else (rect,))
    )
    return partial(
        from_feature,
        spatial=[BBoxFilter(r) for r in boxes],
        where=where,
        precision=precision,
        binary=binary,
        selected=None if columns is None else frozenset(columns),
        predicate=predicate,
        as_shapely=as_shapely,
        as_row=as_row,
    )


def deserialize(data, rect=None, header_meta_fn=None, config=None, **options):
    convert = converter(rect, **options)
    for item in generic.deserialize(data, rect, convert, header_meta_fn, config):
        if item is not SKIP:
            yield item


def deserialize_http(url, rect=None, header_meta_fn=None, config=None, **options):
    convert = converter(rect, **options)
    for item in generic.deserialize_http(url, rect, convert, header_meta_fn, config):
        if item is not SKIP:
            yield item


async def deserialize_http_async(
    url, rect=None, header_meta_fn=None, config=None, **options
):
    convert = converter(rect, **options)
    async for item in generic.deserialize_http_async(
        url, rect, convert, header_meta_fn, config
    ):
        if item is not SKIP:
            yield item


async def deserialize_stream(stream, header_meta_fn=None, config=None):
    async for item in generic.deserialize_stream(
        stream, from_feature, header_meta_fn, config
    ):
        yield item
