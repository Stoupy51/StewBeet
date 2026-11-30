"""Moving the lines of a page: right by pixels, down by whole lines of text."""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from collections.abc import Callable
from typing import TYPE_CHECKING

from beet.core.utils import TextComponent

if TYPE_CHECKING:
	from ..manual import Manual

# Constants
LINE_HEIGHT: int = 9
""" Pixels between two lines of dialog text, Minecraft's font line height. """


def moved(manual: Manual, parts: list[TextComponent], offset: tuple[int, int], *, manual_font_inherited: bool) -> list[TextComponent]:
	""" The parts moved right by ``offset[0]`` pixels and down by ``offset[1]`` pixels rounded to whole lines of text.

	The spaces opening and closing every line cancel out, so the dialog centers each line as before and the move stays exact.
	A component nested in a list is moved as one block, so its own line breaks keep their place.
	The spaces are glyphs of the manual font: they name it themselves unless the parts inherit it from the page.

	>>> moved(None, ["a", "\\nb"], (0, 18), manual_font_inherited=True)
	['\\n\\n', 'a', '\\nb']
	"""
	x, y = offset
	if x:
		def space(pixels: int) -> TextComponent:
			glyph: str = manual.glyphs.add_space(pixels)
			return glyph if manual_font_inherited else {"text": glyph, "font": manual.config.font}

		parts = wrap_lines(parts, lambda _line: [space(x)], space(-x))
	return ["\n" * round(y / LINE_HEIGHT), *parts] if y else parts


def split_lines(part: TextComponent) -> list[TextComponent]:
	""" The part cut at its line breaks, a component of text keeping its style on every piece.

	>>> split_lines("a\\nb")
	['a', 'b']
	>>> split_lines({"text": "a\\n", "color": "red"})
	[{'text': 'a', 'color': 'red'}, '']
	"""
	if isinstance(part, str):
		return list(part.split("\n"))
	if isinstance(part, dict) and isinstance(part.get("text"), str) and "\n" in part["text"]:
		return [{**part, "text": text} if text else "" for text in part["text"].split("\n")]
	return [part]


def wrap_lines(parts: list[TextComponent], starts: Callable[[int], list[TextComponent]], end: TextComponent) -> list[TextComponent]:
	""" The parts with ``starts(n)`` opening their line ``n`` and ``end`` closing every line.

	>>> wrap_lines(["a\\nb", {"text": "c"}], lambda line: [f"<{line}"], ">")
	['<0', 'a', '>', '\\n', '<1', 'b', {'text': 'c'}, '>']
	"""
	content: list[TextComponent] = list(starts(0))
	line: int = 0
	for part in parts:
		for index, piece in enumerate(split_lines(part)):
			if index > 0:
				line += 1
				content += [end, "\n", *starts(line)]
			if piece:
				content.append(piece)
	content.append(end)
	return content

