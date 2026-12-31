"""Encode GeoJSON features in input order."""

import json
from io import BytesIO
from os import PathLike
from shutil import copyfileobj
from struct import pack
from tempfile import SpooledTemporaryFile

import flatbuffers
import numpy as np
from shapely.geometry import shape

from flatgeobuf.constants import magicbytes
from flatgeobuf.FlatGeobuf import Column, Crs, Feature, Header
from flatgeobuf.FlatGeobuf.ColumnType import ColumnType as CT
from flatgeobuf.generic.feature import _NUMERIC
from flatgeobuf.generic.geometry import build_geometry
from flatgeobuf.geojson.geometry import parse_geometry
from flatgeobuf.packedrtree import _NODE, generate_level_bounds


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
    data = bytearray()
    for index, (name, kind) in enumerate(schema.items()):
        value = properties.get(name)
        if value is None:
            continue
        data.extend(pack("<H", index))
        if kind in _NUMERIC:
            data.extend(_NUMERIC[kind].pack(value))
        else:
            if kind == CT.Json:
                value = json.dumps(value, allow_nan=False)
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
    return b.Output()


def dump(collection, file, *, index_node_size=0, name="features", epsg=None):
    """Write a FeatureCollection or iterable of features to a path or binary stream."""
    if index_node_size != 0 and not 2 <= index_node_size <= 65535:
        raise ValueError("Invalid index node size")
    features = list(
        collection["features"] if isinstance(collection, dict) else collection
    )
    schema = _schema(features)
    kinds = set()
    leaves = []
    dimensions = set()
    with SpooledTemporaryFile(max_size=4194304) as body:
        for feature in features:
            b = flatbuffers.Builder(256)
            geometry = feature.get("geometry")
            if geometry is not None:
                parsed = parse_geometry(geometry)
                kinds.add(parsed["type"])
                geom = shape(geometry)
                if geom.is_empty or not np.isfinite(geom.bounds).all():
                    raise ValueError("Invalid geometry bounds")
                dimensions.update(_dimensions(parsed))
                leaves.append((*geom.bounds, body.tell()))
                offset = build_geometry(b, parsed)
            elif index_node_size:
                raise ValueError("Cannot index null geometry")
            props = b.CreateByteVector(
                _properties(schema, feature.get("properties") or {})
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
            schema,
            len(features),
            next(iter(kinds)) if len(kinds) == 1 else 0,
            next(iter(dimensions), (False,) * 4),
            _bounds(leaves) if leaves else None,
            index_node_size,
            name,
            epsg,
        )
        body.seek(0)
        from contextlib import nullcontext

        with (
            open(file, "wb")
            if isinstance(file, (str, PathLike))
            else nullcontext(file) as out
        ):
            out.write(magicbytes)
            out.write(header)
            if leaves and index_node_size:
                for node in _index(leaves, index_node_size):
                    out.write(node)
            copyfileobj(body, out)


def dumps(collection, **kwargs) -> bytes:
    with BytesIO() as stream:
        dump(collection, stream, **kwargs)
        return stream.getvalue()
