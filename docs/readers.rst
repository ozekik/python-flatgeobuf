Readers
========

.. currentmodule:: flatgeobuf

Readers yield individual ``geojson.Feature`` objects. Both accept an optional
:ref:`bbox` and a ``header_meta_fn`` callback. When iteration begins, the
reader calls this function with the file header before yielding any features.
See :doc:`options` for filtering, output precision and HTTP settings.

.. autoclass:: Reader

   Pass a path, a binary stream, a read-only mmap or an open binary fsspec file.
   Keep caller-owned files open during iteration.

   .. code-block:: python

      import flatgeobuf as fgb

      with open("countries.fgb", "rb") as file:
          reader = fgb.Reader(file, header_meta_fn=print)
          for feature in reader:
              print(feature.properties["name"])

.. autoclass:: HTTPReader

   Iterate over a FlatGeobuf URL using ``for`` or ``async for``.
   A server that ignores Range may return the whole dataset.
   See the :doc:`quickstart` for an async example.

   .. code-block:: python

      import flatgeobuf as fgb

      url = "https://raw.githubusercontent.com/ozekik/python-flatgeobuf/master/tests/data/countries.fgb"
      for feature in fgb.HTTPReader(url):
          print(feature.properties["name"])

Sequential streams
------------------

Pass binary pipes to :class:`Reader`. Non-seekable streams support a single
pass. The reader discards the spatial index in chunks before reading features.

.. autofunction:: deserialize_stream

   Iterate over an :class:`asyncio.StreamReader` with
   ``async for feature in fgb.deserialize_stream(stream)``.

Geometry and tabular outputs
----------------------------

Both readers provide these methods. Install GeoPandas or PyArrow separately
for the corresponding tabular output. Both reserve the column name ``geometry``.

.. automethod:: Reader.geometries

   Coordinates retain full precision unless you set ``precision``. Spatial queries exclude null geometries.

.. automethod:: Reader.to_geopandas

   Build a GeoDataFrame using the header CRS when available.
   Empty results retain the projected header columns and their types.

.. automethod:: Reader.iter_batches

   Yield PyArrow RecordBatches with WKB geometry and UTF-8 JSON properties.
   Binary columns use Arrow strings when ``binary="base64"``.
   This requires a shared header schema. Set ``batch_size`` to control rows per batch.

Shapely and tabular outputs use XY or XYZ. See :doc:`writers` for how the
GeoJSON interface preserves additional dimensions.
