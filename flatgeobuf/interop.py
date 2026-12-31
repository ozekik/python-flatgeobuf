"""Optional tabular interfaces. Import their dependencies only on use."""

import json
from copy import copy
from itertools import islice

from flatgeobuf.FlatGeobuf.ColumnType import ColumnType as CT


def _capture(reader):
    headers = []
    query = copy(reader)

    def capture(header):
        headers.append(header)
        if reader.header_meta_fn:
            reader.header_meta_fn(header)

    if reader.limit == 0:
        from flatgeobuf.geojson.reader import HTTPReader, inspect, inspect_http

        capture(
            inspect_http(reader.url, options=reader.options)
            if isinstance(reader, HTTPReader)
            else inspect(reader.file)
        )
        return headers, iter(())
    query.filters = {**reader.filters, "as_row": True}
    query.header_meta_fn = capture
    return headers, iter(query)


def _crs(header):
    crs = header.crs
    if crs:
        if crs.wkt:
            return crs.wkt
        if crs.code or crs.code_string:
            return f"{crs.org or 'EPSG'}:{crs.code or crs.code_string}"


def _columns(reader, header):
    selected = reader.filters["columns"]
    columns = {
        c.name: c.type
        for c in header.columns or []
        if selected is None or c.name in selected
    }
    if "geometry" in columns:
        raise ValueError("Reserved column name: geometry")
    return columns


def to_geopandas(reader):
    import geopandas as gpd
    import pandas as pd

    headers, features = _capture(reader)
    rows = []
    geometries = []
    for props, geom in features:
        if "geometry" in props:
            raise ValueError("Reserved column name: geometry")
        rows.append(props)
        geometries.append(geom)
    # Construct nullable columns directly to preserve integer precision.
    types = {
        CT.Bool: "boolean",
        CT.Byte: "Int8",
        CT.UByte: "UInt8",
        CT.Short: "Int16",
        CT.UShort: "UInt16",
        CT.Int: "Int32",
        CT.UInt: "UInt32",
        CT.Long: "Int64",
        CT.ULong: "UInt64",
        CT.Float: "Float32",
        CT.Double: "Float64",
        CT.String: "string",
        CT.DateTime: "string",
        CT.Binary: "object",
        CT.Json: "object",
    }
    columns = _columns(reader, headers[0])
    for row in rows:
        for key in row:
            columns.setdefault(key, None)
    data = {}
    for name, kind in columns.items():
        values = [row.get(name) for row in rows]
        data[name] = pd.array(values, dtype=types[kind]) if kind in types else values
    return gpd.GeoDataFrame(
        data,
        index=range(len(rows)),
        geometry=geometries,
        crs=_crs(headers[0]),
    )


def iter_batches(reader, batch_size=65536):
    """Yield Arrow RecordBatches with WKB geometry and JSON encoded as UTF-8."""
    import pyarrow as pa

    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    types = {
        CT.Bool: pa.bool_(),
        CT.Byte: pa.int8(),
        CT.UByte: pa.uint8(),
        CT.Short: pa.int16(),
        CT.UShort: pa.uint16(),
        CT.Int: pa.int32(),
        CT.UInt: pa.uint32(),
        CT.Long: pa.int64(),
        CT.ULong: pa.uint64(),
        CT.Float: pa.float32(),
        CT.Double: pa.float64(),
        CT.Binary: pa.string() if reader.filters["binary"] == "base64" else pa.binary(),
        CT.String: pa.string(),
        CT.DateTime: pa.string(),
        CT.Json: pa.string(),
    }
    headers, features = _capture(reader)
    schema = None
    while batch := list(islice(features, batch_size)):
        if schema is None:
            columns = _columns(reader, headers[0])
            fields = [(name, types[kind]) for name, kind in columns.items()]
            crs = _crs(headers[0])
            schema = pa.schema(
                [*fields, ("geometry", pa.binary())],
                metadata={"crs": crs} if crs else None,
            )
        if any(not props.keys() <= columns.keys() for props, _ in batch):
            raise ValueError("Arrow batches require a shared header schema")
        arrays = []
        for name, kind in columns.items():
            if kind == CT.Json:
                values = [
                    json.dumps(props[name]) if name in props else None
                    for props, _ in batch
                ]
            else:
                values = [props.get(name) for props, _ in batch]
            arrays.append(pa.array(values, type=types[kind]))
        arrays.append(
            pa.array(
                [g.wkb if g is not None else None for _, g in batch], type=pa.binary()
            )
        )
        yield pa.RecordBatch.from_arrays(arrays, schema=schema)
