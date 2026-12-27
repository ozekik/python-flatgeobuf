project = "flatgeobuf"
author = "Kentaro Ozeki"
copyright = "2026, flatgeobuf contributors"

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.githubpages",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
]
exclude_patterns = ["_build"]
autodoc_typehints = "none"

html_theme = "sphinx_book_theme"
html_title = "flatgeobuf documentation"
html_theme_options = {
    "repository_url": "https://github.com/ozekik/python-flatgeobuf",
    "use_repository_button": True,
}
