Quickstart
==========

Install the package with ``pip install flatgeobuf``, then download
:download:`countries.fgb <../tests/data/countries.fgb>` to your working directory.

Read a local file
-----------------

Open the file in binary mode. :func:`flatgeobuf.load` returns a GeoJSON
feature collection that you can use after closing the file.

.. code-block:: python

   import flatgeobuf as fgb

   with open("countries.fgb", "rb") as file:
       countries = fgb.load(file)

   print(len(countries.features))

.. _bbox:

Select features by location
---------------------------

Pass ``bbox=(min_x, min_y, max_x, max_y)`` in the file's coordinate system.
For this dataset the coordinates are longitude and latitude in degrees.

.. code-block:: python

   bbox = (138.0, 35.0, 141.0, 37.0)
   with open("countries.fgb", "rb") as file:
       for feature in fgb.Reader(file, bbox=bbox):
           print(feature.properties["name"])
   # Japan

The filter returns whole features whose geometries intersect the box.
It does not clip geometries to the box.

Read over HTTP
--------------

For indexed files on servers that support HTTP byte ranges, the reader can
use the spatial index to skip unrelated parts of the file.

.. code-block:: python

   url = "https://raw.githubusercontent.com/ozekik/python-flatgeobuf/master/tests/data/countries.fgb"
   result = fgb.load_http(url, bbox=bbox)
   print(result.features[0].properties["name"])
   # Japan

In a notebook with top-level ``await``, you can also use the async interfaces.

.. code-block:: python

   result = await fgb.load_http_async(url, bbox=bbox)

   async for feature in fgb.HTTPReader(url, bbox=bbox):
       print(feature.properties["name"])

.. note::

   CPython runs HTTP requests in worker threads. On Pyodide, patched
   urllib runs on the browser thread.
