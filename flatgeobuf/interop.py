"""Optional tabular interfaces. Import their dependencies only on use."""

import json
from copy import copy
from itertools import islice

from shapely.geometry import shape

from flatgeobuf.FlatGeobuf.ColumnType import ColumnType as CT


def _capture(reader):
    headers = []
    query = copy(reader)

    def capture(header):
        headers.append(header)
        if reader.header_meta_fn:
            reader.header_meta_fn(header)

    query.header_meta_fn = capture
    return headers, iter(query)


def _crs(header):
    crs = header.crs
    if crs:
        if crs.wkt:
            return crs.wkt
        if crs.code or crs.code_string:
            return f"{crs.org or 'EPSG'}:{crs.code or crs.code_string}"


def to_geopandas(reader):
    import geopandas as gpd
    import pandas as pd

    headers, features = _capture(reader)
    rows = []
    geometries = []
    for feature in features:
        if "geometry" in feature.properties:
            raise ValueError("Reserved column name: geometry")
        rows.append(feature.properties)
        geometries.append(shape(feature.geometry) if feature.geometry else None)
    # Build nullable integers from the original values before pandas infers floats.
    types = {CT.Long: "Int64", CT.ULong: "UInt64"}
    columns = (headers[0].columns or []) if headers else []
    dtypes = {c.name: types[c.type] for c in columns if c.type in types}
    data = {}
    for name in dict.fromkeys(key for row in rows for key in row):
        values = [row.get(name) for row in rows]
        data[name] = pd.array(values, dtype=dtypes[name]) if name in dtypes else values
    return gpd.GeoDataFrame(
        data,
        index=range(len(rows)),
        geometry=geometries,
        crs=_crs(headers[0]) if headers else None,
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
        CT.Binary: pa.binary(),
        CT.String: pa.string(),
        CT.DateTime: pa.string(),
        CT.Json: pa.string(),
    }
    headers, features = _capture(reader)
    selected = reader.filters["columns"]
    schema = None
    while batch := list(islice(features, batch_size)):
        if schema is None:
            columns = {
                c.name: c.type
                for c in headers[0].columns or []
                if selected is None or c.name in selected
            }
            if "geometry" in columns:
                raise ValueError("Reserved column name: geometry")
            fields = [(name, types[kind]) for name, kind in columns.items()]
            crs = _crs(headers[0])
            schema = pa.schema(
                [*fields, ("geometry", pa.binary())],
                metadata={"crs": crs} if crs else None,
            )
        rows = []
        for f in batch:
            if f.properties.keys() - columns.keys():
                raise ValueError("Arrow batches require a shared header schema")
            row = {
                k: json.dumps(v) if columns[k] == CT.Json else v
                for k, v in f.properties.items()
            }
            row["geometry"] = shape(f.geometry).wkb if f.geometry else None
            rows.append(row)
        yield pa.RecordBatch.from_pylist(rows, schema=schema)
