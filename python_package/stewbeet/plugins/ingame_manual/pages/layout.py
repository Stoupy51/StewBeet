"""Counting the lines of a page, and moving them: right by pixels, down by whole lines of text."""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING

from beet.core.utils import TextComponent
from stouputils.typing import JsonDict

if TYPE_CHECKING:
	from ..manual import Manual

# Constants
LINE_HEIGHT: int = 9
""" Pixels between two lines of dialog text, Minecraft's font line height. """

LINE_BASELINE: int = 7
""" Pixels from the top of a line of text to its baseline, where a glyph of ascent 0 starts. """

BODY_PADDING: int = 4
""" Pixels Minecraft leaves blank on each side of a dialog body. """

BODY_WIDTH: int = 132
""" Pixels a line of a page body can fill, unless the page needs more. """

DEFAULT_ADVANCES: dict[str, int] = {
	char: advance
	for advance, chars in {2: "!',.:;i|", 3: "`l", 4: " \"()*I[]t{}", 5: "<>fk", 7: "@~"}.items()
	for char in chars
}
""" Pixels Minecraft's default font advances by for a character, 6 for the ones not listed. """


def count_lines(content: TextComponent, width: int = BODY_WIDTH) -> int:
	""" The lines a dialog draws for a page body, the text of Minecraft's default font wrapping between words.

	The glyphs of the other fonts count as fitting their line, since the pages lay them out to.

	>>> count_lines(["a\\n", {"text": "b\\n\\n"}, [{"text": "c"}]])
	4
	>>> count_lines(["Every recipe that uses custom items ", {"text": "must"}, " be crafted using the Heavy Workbench."])
	4
	>>> count_lines([{"text": "", "font": "mypack:manual"}, "a" * 100])
	1
	"""
	lines, before_word, word = 1, 0, 0
	for char, advance in advances(content, {}):
		if char == "\n":
			lines, before_word, word = lines + 1, 0, 0
		elif char == " ":
			before_word, word = before_word + word + advance, 0
		elif before_word + word + advance > width:
			lines, before_word, word = lines + 1, 0, (word if before_word else 0) + advance
		else:
			word += advance
	return lines


def advances(content: TextComponent, style: JsonDict) -> Iterator[tuple[str, int]]:
	""" Each character of a component with the pixels it advances by, 0 in another font than Minecraft's default one.

	>>> list(advances(["if", {"text": "a", "bold": True}], {}))
	[('i', 2), ('f', 5), ('a', 7)]
	>>> list(advances([{"text": "", "font": "mypack:manual"}, ["a"]], {}))  # the first element hands its style to the others
	[('a', 0)]
	"""
	if isinstance(content, list):
		style = style | content[0] if content and isinstance(content[0], dict) else style
		for part in content:
			yield from advances(part, style)
	elif isinstance(content, dict):
		for part in [content.get("text", ""), *content.get("extra", [])]:
			yield from advances(part, style | content)
	elif style.get("font", "minecraft:default") != "minecraft:default":
		yield from ((char, 0) for char in str(content))
	else:
		yield from ((char, DEFAULT_ADVANCES.get(char, 6) + bool(style.get("bold"))) for char in str(content))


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

