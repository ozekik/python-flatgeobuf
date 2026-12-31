Writers
========

.. currentmodule:: flatgeobuf

Pass a GeoJSON FeatureCollection or an iterable of features. The writer
materializes the input to infer a shared schema and preserves input order.

.. code-block:: python

   import flatgeobuf as fgb

   features = fgb.Reader("countries.fgb", limit=10)
   fgb.dump(features, "sample.fgb", name="sample", epsg=4326, index_node_size=16)
   data = fgb.dumps(fgb.load("sample.fgb"))

.. autofunction:: dump

.. autofunction:: dumps

   Return FlatGeobuf bytes. Accepts the same writer options as :func:`dump`.

Spatial index and metadata
--------------------------

The default ``index_node_size=0`` omits the index. Values from 2 through
65535 enable a packed index. Null geometries require an unindexed file.
Supply the CRS and dataset name explicitly with ``epsg`` and ``name``.
The writer omits feature IDs outside properties, null property values
and original column metadata.

Property types
--------------

Integer columns use signed 64-bit ``Long`` or, when necessary,
unsigned 64-bit ``ULong``. If neither can represent all values,
the writer raises ``OverflowError``.

Mixed types use ``Json`` unless binary values are involved, in which
case the writer raises ``TypeError``. Null values are ignored during
type inference.

Dimensions
----------

Use nonempty geometries with consistent dimensions. The GeoJSON reader
and writer preserve M, T and TM as ``fgb:m``, ``fgb:t`` and ``fgb:tm`` arrays
in vertex order. GeometryCollection children carry their own arrays.
