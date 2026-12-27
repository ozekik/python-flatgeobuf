Readers
========

.. currentmodule:: flatgeobuf

Readers yield individual ``geojson.Feature`` objects. Both accept an optional
:ref:`bbox` and a ``header_meta_fn`` callback. When iteration begins, the
reader calls this function with the file header before yielding any features.

.. autoclass:: Reader

   Iterate over a seekable binary file. Keep the file open during iteration.

   .. code-block:: python

      import flatgeobuf as fgb

      with open("countries.fgb", "rb") as file:
          reader = fgb.Reader(file, header_meta_fn=print)
          for feature in reader:
              print(feature.properties["name"])

.. autoclass:: HTTPReader

   Iterate over a FlatGeobuf URL using ``for`` or ``async for``.
   Both interfaces require a server that supports HTTP range requests.
   See the :doc:`quickstart` for an async example.

   .. code-block:: python

      import flatgeobuf as fgb

      url = "https://raw.githubusercontent.com/ozekik/python-flatgeobuf/master/tests/data/countries.fgb"
      for feature in fgb.HTTPReader(url):
          print(feature.properties["name"])
