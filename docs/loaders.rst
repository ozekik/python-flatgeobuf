Loaders
========

.. currentmodule:: flatgeobuf

Each loader collects all matching features in a ``geojson.FeatureCollection``.
Omit :ref:`bbox` to read the entire dataset. For incremental processing,
see :doc:`readers`.

.. autofunction:: load

   Read from a seekable binary file opened at the beginning of the dataset.
   The caller is responsible for closing the file.

.. autofunction:: load_http

   Read from a FlatGeobuf URL. Use a server that supports HTTP range requests.

.. autofunction:: load_http_async

   Await this function to get the same result as :func:`load_http`.
   HTTP requests can still block the event loop.
