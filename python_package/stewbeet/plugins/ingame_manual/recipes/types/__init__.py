""" 🗂️ Built-in recipe-type renderers, one module per family.

PEP 810 defers these imports. Call :func:`~..registry.load_builtin_renderers` to populate the registry.
"""

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from . import awakened_forge, furnace, linear, shaped, smithing

__all__ = ["awakened_forge", "furnace", "linear", "shaped", "smithing"]

