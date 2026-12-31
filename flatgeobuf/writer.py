"""Encode GeoJSON features as FlatGeobuf."""

import json
import pickle
from contextlib import contextmanager, nullcontext, suppress
from io import BytesIO, UnsupportedOperation
from os import PathLike
from shutil import copyfileobj
from struct import pack
from tempfile import SpooledTemporaryFile

import flatbuffers
import numpy as np
from shapely.geometry import shape

from flatgeobuf.constants import MAX_HEADER_BYTES, magicbytes
from flatgeobuf.errors import InvalidHeaderError
from flatgeobuf.FlatGeobuf import Column, Crs, Feature, Header
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType as CT
from flatgeobuf.generic.feature import _NUMERIC
from flatgeobuf.generic.geometry import build_geometry
from flatgeobuf.geojson.geometry import parse_geometry
from flatgeobuf.packedrtree import _NODE, generate_level_bounds

_SPOOL_LIMIT = 4 * 1024 * 1024


@contextmanager
def _prepare(features, schema):
    if schema is not None:
        kinds = {}
        for name, label in schema.items():
            if not isinstance(name, str) or not name:
                raise ValueError("Expected nonempty column name")
            kind = vars(CT).get(label)
            if kind not in range(CT.Binary + 1):
                raise ValueError(f"Unknown column type {label!r}")
            kinds[name] = kind
        yield kinds, features
    elif isinstance(features, (list, tuple)):
        yield _schema(features), features
    else:
        # Snapshot each yield before the producer can mutate it. Only replay
        # records written here, never deserialize external files with pickle.
        with SpooledTemporaryFile(max_size=_SPOOL_LIMIT) as spool:

            def snapshot():
                for feature in features:
                    pickle.dump(
                        (feature.get("geometry"), feature.get("properties")), spool
                    )
                    yield feature

            def replay():
                while spool.tell() < end:
                    geometry, properties = pickle.load(spool)
                    yield {"geometry": geometry, "properties": properties}

            kinds = _schema(snapshot())
            end = spool.tell()
            spool.seek(0)
            yield kinds, replay()


def _schema(features):
    kinds = {}
    integer_ranges = {}
    for feature in features:
        for name, value in (feature.get("properties") or {}).items():
            if not isinstance(name, str) or not name:
                raise ValueError("Expected nonempty column name")
            if value is None:
                continue
            kind = {
                bool: CT.Bool,
                int: CT.Long,
                float: CT.Double,
                str: CT.String,
                bytes: CT.Binary,
                list: CT.Json,
                dict: CT.Json,
            }.get(type(value))
            if kind is None:
                raise TypeError(f"Unsupported value for {name}")
            if kind == CT.Long:
                low, high = integer_ranges.get(name, (value, value))
                integer_ranges[name] = min(low, value), max(high, value)
            previous = kinds.setdefault(name, kind)
            if previous != kind:
                if CT.Binary in (previous, kind):
                    raise TypeError(f"Incompatible types for {name}")
                kinds[name] = CT.Json
    for name, (low, high) in integer_ranges.items():
        if kinds[name] != CT.Long or -(2**63) <= low <= high < 2**63:
            continue
        if 0 <= low <= high < 2**64:
            kinds[name] = CT.ULong
        else:
            raise OverflowError(
                f"Column {name!r} cannot fit in a signed or unsigned 64-bit integer"
            )
    return kinds


def _properties(schema, properties):
    if unknown := {
        k for k, v in properties.items() if k not in schema and v is not None
    }:
        raise ValueError(f"Undeclared columns: {unknown}")
    data = bytearray()
    for index, (name, kind) in enumerate(schema.items()):
        value = properties.get(name)
        if value is None:
            continue
        data.extend(pack("<H", index))
        if kind in _NUMERIC:
            if kind == CT.Bool and not isinstance(value, bool):
                raise TypeError(f"Expected boolean for {name}")
            data.extend(_NUMERIC[kind].pack(value))
        else:
            if kind == CT.Json:
                value = json.dumps(value, allow_nan=False)
            if not isinstance(value, bytes if kind == CT.Binary else str):
                raise TypeError(f"Incompatible value for {name}")
            raw = value if kind == CT.Binary else value.encode()
            data.extend(pack("<I", len(raw)))
            data.extend(raw)
    return data


def _bounds(items):
    return (
        min(x[0] for x in items),
        min(x[1] for x in items),
        max(x[2] for x in items),
        max(x[3] for x in items),
    )


def _hilbert_key(leaf, bounds):
    """Map the center of a bounding box to a 16-bit Hilbert grid."""

    def axis(i):
        lo, hi = bounds[i], bounds[i + 2]
        if hi == lo:
            return 0
        center = leaf[i] / 2 + leaf[i + 2] / 2
        return int(65535 * ((center - lo) / (hi - lo)))

    x, y = axis(0), axis(1)
    distance = 0
    for bit in range(15, -1, -1):
        rx, ry = (x >> bit) & 1, (y >> bit) & 1
        distance = (distance << 2) | ((3 * rx) ^ ry)
        if not ry:
            if rx:
                x, y = ~x, ~y
            x, y = y, x
    return distance


def _sort_leaves(leaves, bounds, size):
    """Rebase offsets for the index and retain source spans for the body."""
    order = sorted(range(len(leaves)), key=lambda i: _hilbert_key(leaves[i], bounds))
    spans = []
    offset = 0
    sorted_leaves = []
    for i in order:
        start = leaves[i][4]
        end = leaves[i + 1][4] if i + 1 < len(leaves) else size
        spans.append((start, end - start))
        sorted_leaves.append((*leaves[i][:4], offset))
        offset += end - start
    return sorted_leaves, spans


def _index(leaves, size):
    levels = [leaves]
    for start, _ in generate_level_bounds(len(leaves), size)[:-1]:
        children = levels[-1]
        levels.append(
            [
                (*_bounds(children[i : i + size]), start + i)
                for i in range(0, len(children), size)
            ]
        )
    for level in reversed(levels):
        for node in level:
            yield _NODE.pack(*node)


def _dimensions(parsed):
    if parsed.get("parts"):
        for part in parsed["parts"]:
            yield from _dimensions(part)
    else:
        yield tuple(bool(parsed.get(k)) for k in ("z", "m", "t", "tm"))


def _header(schema, count, kind, dimensions, bounds, node_size, name, epsg):
    b = flatbuffers.Builder(256)
    columns = []
    for key, value in schema.items():
        label = b.CreateString(key)
        Column.Start(b)
        Column.AddName(b, label)
        Column.AddType(b, value)
        columns.append(Column.End(b))
    Header.StartColumnsVector(b, len(columns))
    for col in reversed(columns):
        b.PrependUOffsetTRelative(col)
    vector = b.EndVector()
    title = b.CreateString(name)
    if bounds:
        envelope = b.CreateNumpyVector(np.asarray(bounds, dtype="<f8"))
    if epsg:
        Crs.Start(b)
        Crs.AddCode(b, epsg)
        crs = Crs.End(b)
    Header.Start(b)
    Header.AddName(b, title)
    Header.AddColumns(b, vector)
    Header.AddFeaturesCount(b, count)
    Header.AddIndexNodeSize(b, node_size)
    Header.AddHasZ(b, dimensions[0])
    Header.AddHasM(b, dimensions[1])
    Header.AddHasT(b, dimensions[2])
    Header.AddHasTm(b, dimensions[3])
    Header.AddGeometryType(b, kind)
    if bounds:
        Header.AddEnvelope(b, envelope)
    if epsg:
        Header.AddCrs(b, crs)
    b.FinishSizePrefixed(Header.End(b))
    data = b.Output()
    if len(data) - 4 > MAX_HEADER_BYTES:
        raise InvalidHeaderError("Invalid header size")
    return data


def dump(
    collection,
    file,
    *,
    index_node_size=0,
    name="features",
    epsg=None,
    schema=None,
    hilbert_sort=False,
):
    """Write a FeatureCollection or iterable of features to a path or binary stream."""
    if index_node_size != 0 and not 2 <= index_node_size <= 65535:
        raise ValueError("Invalid index node size")
    if hilbert_sort and not index_node_size:
        raise ValueError("Hilbert sorting requires a spatial index")
    features = collection["features"] if isinstance(collection, dict) else collection
    bounds = None
    count = 0
    kinds = set()
    leaves = []
    dimensions = set()
    with (
        _prepare(features, schema) as (columns, records),
        SpooledTemporaryFile(max_size=_SPOOL_LIMIT) as body,
    ):
        if len(columns) > 65536:
            raise ValueError("Too many columns")
        for count, feature in enumerate(records, 1):
            b = flatbuffers.Builder(256)
            geometry = feature.get("geometry")
            if geometry is not None:
                parsed = parse_geometry(geometry)
                kinds.add(parsed["type"])
                geom = shape(geometry)
                if geom.is_empty or not np.isfinite(geom.bounds).all():
                    raise ValueError("Invalid geometry bounds")
                dimensions.update(_dimensions(parsed))
                extent = geom.bounds
                bounds = _bounds((bounds, extent)) if bounds else extent
                if index_node_size:
                    leaves.append((*extent, body.tell()))
                offset = build_geometry(b, parsed)
            elif index_node_size:
                raise ValueError("Cannot index null geometry")
            props = b.CreateByteVector(
                _properties(columns, feature.get("properties") or {})
            )
            Feature.Start(b)
            if geometry is not None:
                Feature.AddGeometry(b, offset)
            Feature.AddProperties(b, props)
            b.FinishSizePrefixed(Feature.End(b))
            body.write(b.Output())
        if len(dimensions) > 1:
            raise ValueError("Inconsistent geometry dimensions")
        header = _header(
            columns,
            count,
            next(iter(kinds)) if len(kinds) == 1 else 0,
            next(iter(dimensions), (False,) * 4),
            bounds,
            index_node_size,
            name,
            epsg,
        )
        if hilbert_sort:
            leaves, spans = _sort_leaves(leaves, bounds, body.tell())
        body.seek(0)

        with (
            open(file, "wb")
            if isinstance(file, (str, PathLike))
            else nullcontext(file) as out
        ):
            overwrite = (
                out is file
                and hasattr(out, "truncate")
                and getattr(out, "seekable", lambda: False)()
                and out.tell() == 0
            )
            out.write(magicbytes)
            out.write(header)
            if leaves and index_node_size:
                for node in _index(leaves, index_node_size):
                    out.write(node)
            if hilbert_sort:
                for start, length in spans:
                    body.seek(start)
                    out.write(body.read(length))
            else:
                copyfileobj(body, out)
            if overwrite:
                with suppress(UnsupportedOperation):
                    out.truncate()


def dumps(collection, **kwargs) -> bytes:
    with BytesIO() as stream:
        dump(collection, stream, **kwargs)
        return stream.getvalue()
