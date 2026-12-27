# python-flatgeobuf

[![PyPI](https://img.shields.io/pypi/v/flatgeobuf.svg)](https://pypi.org/project/flatgeobuf/)
[![build](https://github.com/ozekik/python-flatgeobuf/actions/workflows/ci.yaml/badge.svg)](https://github.com/ozekik/python-flatgeobuf/actions/workflows/ci.yaml)
[![Coverage Status](https://raw.githubusercontent.com/ozekik/python-flatgeobuf/python-coverage-comment-action-data/badge.svg)](https://github.com/ozekik/python-flatgeobuf/tree/python-coverage-comment-action-data)
[![PyPI downloads](https://img.shields.io/pypi/dm/flatgeobuf.svg)](https://pypistats.org/packages/flatgeobuf)

A Python library for reading and writing [FlatGeobuf](https://flatgeobuf.org/).
Ported from the official [TypeScript implementation](https://github.com/flatgeobuf/flatgeobuf/tree/master/src/ts).

## Features

- Minimal dependencies
- Simple API
- Supports cloud-optimized bounding box filtering
- Works on [JupyterLite](https://github.com/jupyterlite/jupyterlite) ([Pyodide](https://pyodide.org/))

## Installation

```bash
pip install flatgeobuf
```

## Usage

- [Loaders](#loaders)
    - [`load()`](#load)
    - [`load_http()`](#load_http)
    - [`load_http_async()`](#load_http_async)
- [Readers](#readers)
    - [`Reader`](#reader)
    - [`HTTPReader`](#httpreader)
    - [`HTTPReader` (Async)](#httpreader-async)
- [Query options](#query-options)
- [Streams and HTTP](#streams-and-http)
- [Writing](#writing)
- [Optional integrations](#optional-integrations)

### Loaders

#### `load()`

```python
import flatgeobuf as fgb

# All features
with open("example.fgb", "rb") as f:
    data = fgb.load(f)

# ...or features within a bounding box
with open("example.fgb", "rb") as f:
    data = fgb.load(f, bbox=(-26.5699, 63.1191, -12.1087, 67.0137))

print(data)
# { "type": "FeatureCollection", "features": [...] }
```

#### `load_http()`

```python
import flatgeobuf as fgb

# All features
data = fgb.load_http("https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb")

# ...or features within a bounding box
data = fgb.load_http(
    "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137)
)

print(data)
# { "type": "FeatureCollection", "features": [...] }
```

#### `load_http_async()`

On CPython, blocking HTTP calls run in worker threads. Pyodide uses patched urllib on the browser thread.

```python
import flatgeobuf as fgb

# All features
data = await fgb.load_http_async("https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb")

# ...or features within a bounding box
data = await fgb.load_http_async(
    "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137)
)

print(data)
# { "type": "FeatureCollection", "features": [...] }
```

### Readers

#### `Reader`

```python
import flatgeobuf as fgb

# All features
with open("example.fgb", "rb") as f:
    reader = fgb.Reader(f)
    for feature in reader:
        print(feature)
        # { "type": "Feature", "properties": {...}, "geometry": {...} }

# ...or features within a bounding box
with open("example.fgb", "rb") as f:
    reader = fgb.Reader(f, bbox=(-26.5699, 63.1191, -12.1087, 67.0137))
    for feature in reader:
        print(feature)
        # { "type": "Feature", "properties": {...}, "geometry": {...} }
```

#### `HTTPReader`

```python
import flatgeobuf as fgb

# All features
reader = fgb.HTTPReader("https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb")
for feature in reader:
    print(feature)
    # { "type": "Feature", "properties": {...}, "geometry": {...} }

# ...or features within a bounding box
reader = fgb.HTTPReader(
    "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137)
)
for feature in reader:
    print(feature)
    # { "type": "Feature", "properties": {...}, "geometry": {...} }
```

#### `HTTPReader` (Async)

Async iteration fetches ranges sequentially.

```python
import flatgeobuf as fgb

# All features
reader = fgb.HTTPReader("https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb")
async for feature in reader:
    print(feature)
    # { "type": "Feature", "properties": {...}, "geometry": {...} }

# ...or features within a bounding box
reader = fgb.HTTPReader(
    "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137)
)
async for feature in reader:
    print(feature)
    # { "type": "Feature", "properties": {...}, "geometry": {...} }
```

### Query options

`Reader` and `load` accept a path or a binary file. A caller-owned file stays open.
Use `inspect` or `inspect_http` for the header, including CRS, envelope, dimensions,
columns and declared feature count. A count of zero can also mean unknown.

```python
import flatgeobuf as fgb

path = "tests/data/countries.fgb"
print(fgb.inspect(path).features_count)
reader = fgb.Reader(
    path,
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137),
    columns=["name"],
    where=lambda props: props.get("id") == "ISL",
    limit=1,
)
for feature in reader:
    print(feature.properties["name"])
```

All readers and loaders accept the same query options.

- `bbox=(min_x, min_y, max_x, max_y)` uses finite, ordered bounds in the dataset CRS.
  Use `bboxes=[...]` instead for a union. One query covers the combined envelope,
  then each candidate is tested against the individual boxes and emitted at most once.
- `predicate="intersects"` checks the geometry. `predicate="bbox"` checks its envelope.
- `where` receives all decoded properties before column selection.
  Without it, unselected values skip decoding. Use `columns=[]` to omit all attributes.
  `limit` counts matching features.
- Coordinates retain their original precision. Use `precision=6` for the previous
  six-decimal output. Rounding happens after spatial filtering. Binary properties
  are bytes by default. Use `binary="base64"` for JSON output.
- `config=fgb.Config(max_batch_bytes=4194304, max_batch_features=1024)` controls
  indexed read-ahead. `extra_request_threshold` allows gaps up to 256 KiB by default.
  Individual features can exceed a batch. Set `max_feature_bytes` to reject large records.
- `Reader` and `HTTPReader` expose `geometries()` for unrounded Shapely objects.
  Null geometries yield `None` unless spatial filtering removes them.

### Streams and HTTP

Pass a binary pipe directly to `Reader`. For an `asyncio.StreamReader`, use
`async for feature in fgb.deserialize_stream(stream)`. Sequential reads discard
the index in chunks. Each non-seekable source supports a single pass.

```python
options = fgb.HTTPOptions(timeout=15, retries=2, max_download_bytes=64 * 1024**2)
reader = fgb.HTTPReader(url, options=options, limit=10)
```

HTTP readers and loaders also accept custom request headers via
`HTTPOptions(headers={...})`. Custom headers stay on the original request.
Use `keep_alive=True` for direct HTTP(S) connections to a final URL without
proxies or redirects. When a server ignores Range, the response is cached
in a temporary file after 4 MiB. Set `max_download_bytes=0` to reject full downloads.
The default permits full downloads. On Pyodide the temporary filesystem may use RAM.

### Writing

```python
import flatgeobuf as fgb

features = fgb.Reader("tests/data/countries.fgb", limit=10)
fgb.dump(features, "sample.fgb", name="sample", epsg=4326, index_node_size=16)
data = fgb.dumps(fgb.load("sample.fgb"))
```

Pass a GeoJSON FeatureCollection or iterable of features. The writer materializes
the input to infer a shared schema. It preserves input order and defaults to no
index. Node sizes from 2 through 65535 enable a packed index. Null geometries
require an unindexed file. Use a consistent set of dimensions and nonempty
geometries. Supply CRS and dataset name explicitly. Feature IDs outside properties,
null property values and original column metadata are not serialized.

M, T and TM are stored on GeoJSON geometries as `fgb:m`, `fgb:t` and `fgb:tm`
arrays in vertex order. GeometryCollection children carry their own arrays.
These extra dimensions are preserved by the GeoJSON reader and writer.
Shapely and tabular geometry outputs use XY or XYZ.

### Optional integrations

Install the corresponding package separately.

- `reader.to_geopandas()` builds a GeoDataFrame using the header CRS when available.
- `reader.iter_batches(batch_size=4096)` yields PyArrow RecordBatches with
  WKB in the geometry column and JSON properties as UTF-8 strings. This requires
  a shared header schema. Both tabular interfaces reserve the name `geometry`.
- Pass an open binary fsspec file or a read-only mmap to `Reader`.

Run `python -m benchmarks.read` from the checkout to measure elapsed time,
Python allocation peaks, read calls and bytes read for the bundled countries dataset.

### Running on JupyterLite

1\. Install `flatgeobuf` on JupyterLite:

```python
%pip install flatgeobuf

# ...or
import micropip
await micropip.install("flatgeobuf")
```

2\. Enable HTTP requests in Pyodide via [`pyodide_http`](https://github.com/koenvo/pyodide-http)

```python
import pyodide_http
pyodide_http.patch_all()
```

3\. Run as usual!

```python
import flatgeobuf as fgb

data = fgb.load_http(
    "https://raw.githubusercontent.com/flatgeobuf/flatgeobuf/master/test/data/countries.fgb",
    bbox=(-26.5699, 63.1191, -12.1087, 67.0137)
)

print(data)
# { "type": "FeatureCollection", "features": [...] }
```

## Roadmap

- [x] Read FlatGeobuf
- [x] Write FlatGeobuf
- [ ] Deploy JuptyerLite examples
- [ ] Rewrite some parts in Rust? (parcked R-tree, geometry intersection)

## License

MIT
