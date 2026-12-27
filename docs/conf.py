from pathlib import Path

import jupytext

project = "flatgeobuf"
author = "Kentaro Ozeki"
copyright = "2026, flatgeobuf contributors"

extensions = [
    "myst_parser",
    "jupyterlite_sphinx",
    "sphinx.ext.autodoc",
    "sphinx.ext.githubpages",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
]
myst_heading_anchors = 4
exclude_patterns = ["_build", "generated"]
jupyterlite_content_dir = "_build/lite-contents"
autodoc_typehints = "none"

html_theme = "sphinx_book_theme"
html_title = "flatgeobuf documentation"
html_theme_options = {
    "repository_url": "https://github.com/ozekik/python-flatgeobuf",
    "use_repository_button": True,
}


def export_notebook(app):
    source = Path(app.srcdir) / "jupyterlite.py"
    notebook = jupytext.read(source, fmt="py:percent")
    target = source.parent / "generated" / "jupyterlite.ipynb"
    target.parent.mkdir(exist_ok=True)
    jupytext.write(notebook, target)


def setup(app):
    app.connect("builder-inited", export_notebook)
