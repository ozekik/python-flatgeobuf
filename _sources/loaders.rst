Loaders
========

.. currentmodule:: flatgeobuf

Each loader collects all matching features in a ``geojson.FeatureCollection``.
Omit :ref:`bbox` to read the entire dataset. For incremental processing,
see :doc:`readers`. All loaders accept the same :doc:`options` as readers.

.. autofunction:: load

   Pass a file path or an open binary stream. Caller-owned streams stay open.

.. autofunction:: load_http

   Read from a URL. Range requests allow selective reads on supporting servers.

.. autofunction:: load_http_async

   Await this function to get the same result as :func:`load_http`.


Inspect the header
------------------

Read the dataset name, CRS, envelope, dimensions, columns and declared
feature count without decoding any features. A zero count can mean unknown.

.. autofunction:: inspect

.. autofunction:: inspect_http

.. code-block:: python

   import flatgeobuf as fgb

   header = fgb.inspect("countries.fgb")
   print(header.features_count, header.envelope)
