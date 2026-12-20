"""A pre-built page: passes a ready list of text components straight through.

Used for special pages whose content is produced elsewhere (e.g. the ported
``stardust_forge`` page in :mod:`..special`).
"""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

import copy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from beet.core.utils import TextComponent

from .base import Page

if TYPE_CHECKING:
	from ..manual import Manual


# Hooks can edit the raw text components before page references are resolved.
@dataclass(kw_only=True, slots=True)
class RawPage(Page):
	""" A page that simply yields its pre-built ``content``.

	>>> RawPage(anchor="forge", content=["hello"]).build(None)
	['hello']
	"""
	content: list[TextComponent] = field(default_factory=list[TextComponent])
	""" The ready-made dialog body, deep-copied at build time. """
	content_offset: tuple[int, int] | None = (0, 0)
	""" Not moved unless set, since the content is placed by hand and ``ManualConfig.content_offset`` would shift it. """

	def build(self, manual: Manual) -> list[TextComponent]:
		""" Return a deep copy of ``content`` (so later passes cannot mutate the original). """
		return copy.deepcopy(self.content)

