# ---
# jupyter:
#   kernelspec:
#     display_name: Python (Pyodide)
#     language: python
#     name: python
#   language_info:
#     name: python
# ---

# %% [markdown]
# # JupyterLite and Pyodide
#
# Find Japan in a FlatGeobuf dataset and display its outline. The example uses the sample shipped with this repository.

# %% [markdown] tags=["docs-only"]
# To use JupyterLite, {download}`download the notebook <_build/jupyterlite.ipynb>`, drag it into the file browser in [JupyterLite](https://jupyterlite.github.io/demo/lab/), and open it. Select the Python (Pyodide) kernel and choose **Run → Run All Cells**.

# %% [markdown]
# ## Install FlatGeobuf
#
# The first run needs internet access to install packages and fetch the sample.

# %%
import micropip

await micropip.install("flatgeobuf")

# %% [markdown]
# ## Fetch the country boundaries
#
# Download the sample once and reuse it across queries.

# %%
from io import BytesIO

import flatgeobuf as fgb
from pyodide.http import pyfetch
from shapely.geometry import shape

url = "https://raw.githubusercontent.com/ozekik/python-flatgeobuf/master/tests/data/countries.fgb"
response = await pyfetch(url)
response.raise_for_status()
countries = await response.bytes()

# %% [markdown]
# ## Select a region
#
# The four coordinates are west, south, east, and north in degrees. The selection prints `Japan`.

# %%
bbox = (138.0, 35.0, 141.0, 37.0)
result = fgb.load(BytesIO(countries), bbox=bbox)
for feature in result.features:
    print(feature.properties["name"])

# %% [markdown]
# ## Display the first match
#
# The filter keeps the entire geometry, even when only part of the country intersects the box.

# %%
geometry = shape(result.features[0].geometry) if result.features else None
if geometry is None:
    print("No countries intersect this box.")
geometry

# %% [markdown] tags=["docs-only"]
#
# ![Outline of Japan](japan.svg)
