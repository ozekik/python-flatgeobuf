Writers
========

.. currentmodule:: flatgeobuf

Pass a GeoJSON FeatureCollection or an iterable of features. The writer
preserves input order by default. Schema inference buffers one-shot
iterators and spills to disk after 4 MiB.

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
Set ``hilbert_sort=True`` with an index to group nearby features by
the Hilbert order of their bounding box centers. This changes file order
and uses additional memory for offsets during sorting.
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

Pass a complete schema such as ``schema={"id": "ULong", "label": "String"}``
to encode iterators in one pass and retain columns containing only nulls.
Use FlatGeobuf type names (Bool, Byte, UByte, Short, UShort, Int, UInt,
Long, ULong, Float, Double, String, DateTime, Binary or Json).
Supply DateTime values as strings. Undeclared non-null properties raise an error.

Dimensions
----------

Use nonempty geometries with finite coordinates and consistent dimensions.
Polygon rings must be closed and contain at least four positions.
TM values must be unsigned 64-bit integers. The GeoJSON reader
and writer preserve M, T and TM as ``fgb:m``, ``fgb:t`` and ``fgb:tm`` arrays
in vertex order. GeometryCollection children carry their own arrays.

Output limits
-------------

The header may contain up to 10 MiB, excluding its size prefix.
Writing at position zero replaces the contents of a seekable stream
when it supports truncation. At other positions the writer leaves
any trailing data intact.
