# Python 3.15 imports these on first use (`__lazy_modules__`). A pytester
# in-process run drops every module first imported inside it from sys.modules,
# while the plugin keeps its binding to the dropped copy, so the next run mixes
# two copies: Jinja's `namespace()` then fails its own isinstance check.
import jinja2  # noqa: F401
import markdown_it  # noqa: F401
import markupsafe  # noqa: F401

pytest_plugins = ['pytester']
