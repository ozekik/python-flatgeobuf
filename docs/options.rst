Read options
============

.. currentmodule:: flatgeobuf

All :doc:`loaders` and :doc:`readers` accept the following keyword arguments.

Filtering and output
--------------------

.. code-block:: python

   import flatgeobuf as fgb

   reader = fgb.Reader(
       "countries.fgb",
       bbox=(-26.5699, 63.1191, -12.1087, 67.0137),
       where=lambda props: props.get("id") == "ISL",
       columns=["name"],
       limit=1,
   )
   for feature in reader:
       print(feature.properties["name"])

``bbox`` and ``bboxes``
   Supply finite, ordered bounds as ``(min_x, min_y, max_x, max_y)`` in
   the dataset CRS. For multiple boxes, pass ``bboxes=[...]`` alone.
   One query covers the combined envelope. The reader tests each candidate
   against the individual boxes and emits it at most once.

``predicate``
   The default ``"intersects"`` tests the geometry. Use ``"bbox"`` to test
   its envelope, which can include additional features.

``where``, ``columns`` and ``limit``
   The optional ``where`` callable receives all decoded properties before
   column selection. Without it, the reader skips decoding unselected values.
   Use ``columns=[]`` to omit all attributes. The limit counts matching features.

``precision`` and ``binary``
   Coordinates retain their original precision. Set ``precision=6`` for the
   previous six-decimal output. Rounding follows spatial filtering.
   Binary properties default to bytes. Use ``binary="base64"`` for JSON output.

Read-ahead
----------

.. autoclass:: Config

   Pass ``config=fgb.Config(...)`` to tune indexed read-ahead. Defaults are
   4 MiB per batch, 1,024 features and a 256 KiB gap between ranges.
   Individual features can exceed a batch. Use ``max_feature_bytes`` to
   reject large records.

Run ``python -m benchmarks.read`` from the repository root to measure elapsed
time, peak Python allocations, read calls and bytes read for the sample dataset.

HTTP requests
-------------

.. autoclass:: HTTPOptions

   Pass ``options`` to HTTP readers and loaders or :func:`inspect_http`.
   Custom headers apply to the original request. Use ``keep_alive=True``
   for direct HTTP(S) connections to a final URL without proxies or redirects.

   .. code-block:: python

      options = fgb.HTTPOptions(timeout=15, retries=2, max_download_bytes=64 * 1024**2)
      reader = fgb.HTTPReader(url, options=options, limit=10)

   If a server ignores Range, the default permits a full download.
   The cache spills to a temporary file above 4 MiB. On Pyodide this
   filesystem may use RAM. Set ``max_download_bytes=0`` to reject full downloads.

Async iteration fetches ranges sequentially. CPython runs blocking HTTP
calls in worker threads. Pyodide uses patched urllib on the browser thread.
