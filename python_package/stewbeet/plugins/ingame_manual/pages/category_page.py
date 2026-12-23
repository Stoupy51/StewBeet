"""Category page: a clickable grid of the items in one category.

The grid background (item "cases") is drawn as a single 131px-tall bitmap glyph;
clickable per-item glyphs are overlaid on top, each linking to its item page via a deferred :class:`~..refs.PageRef`.
"""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

import copy
import math
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from beet.core.utils import TextComponent
from PIL import Image
from stouputils.typing import JsonDict

from ....core.utils.fonts import add_border, careful_resize, glyph_advance, opaque_width, save_png
from ..glyphs import BORDER_SIZE, MEDIUM_NONE_FONT, SMALL_NONE_FONT, VERY_SMALL_NONE_FONT
from .base import Page
from .layout import LINE_HEIGHT

if TYPE_CHECKING:
	from ..manual import Manual

# Constants
ICON_SIZE: int = 16
""" Pixels of an icon in a grid, unless its page says otherwise. """
ICON_GAP: tuple[int, int] = (3, 2)
""" Pixels between two icons of a grid, across and down, unless its page says otherwise. """


# Manual hooks set the grid's layout once the default pages exist.
@dataclass(kw_only=True, slots=True)
class GridPage(Page):
	""" A page showing items as a clickable grid. """
	columns: int | None = None
	""" Cells per row, None to follow ``ManualConfig.max_items_per_row``. """
	icon_size: int = ICON_SIZE
	""" Pixels of an icon. """
	icon_gap: tuple[int, int] = ICON_GAP
	""" Pixels between two icons, across and down. A row and its gap take whole lines of text (9 pixels), rounded up. """


# Manual hooks can reorder the items before the category grid is drawn.
@dataclass(kw_only=True, slots=True)
class CategoryPage(GridPage):
	""" A page showing every item of one category as a clickable grid. """
	items: list[str] = field(default_factory=list[str])

	def build(self, manual: Manual) -> list[TextComponent]:
		""" Draw the case-grid background glyph and overlay one clickable component per item. """
		file_name: str = (self.title or self.anchor).replace(" ", "_").replace("#", "").lower()
		return grid_page(manual, self, file_name, self.items)


def grid_page(
	manual: Manual,
	page: GridPage,
	file_name: str,
	items: list[str],
	decorate: Callable[[int, JsonDict], None] | None = None,
) -> list[TextComponent]:
	""" A page of item cases over the glyph `font/category/<file_name>.png`, each case overlaid with its item's component.

	Args:
		decorate: Called with each item's index and component before the component is laid out, to change what it shows or does.
	"""
	if (page.icon_size, page.icon_gap) != (ICON_SIZE, ICON_GAP):
		return sized_grid_page(manual, page, file_name, items, decorate)

	config = manual.config
	columns = page.columns or config.max_items_per_row
	simple_case = manual.simple_case
	page_font = manual.glyphs.allocate()
	manual.glyphs.add_provider(page_font, f"{config.project_id}:font/category/{file_name}.png", ascent=1, height=131)

	# The title is shown by the dialog itself, so the body starts with the manual-font base, shadow disabled
	content: list[TextComponent] = [
		{"text": "", "font": config.font, "color": "white", "shadow_color": [0,0,0,0]},
		SMALL_NONE_FONT * config.left_padding + page_font + "\n",
	]
	page_image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
	line: list[TextComponent] = []
	rows: int = 0
	for index, item in enumerate(items):
		item_image = manual.load_item_texture(item)
		if not config.high_resolution:
			resized = careful_resize(item_image, 32)
		else:
			resized = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
			manual.images.high_res_icon(item, item_image)
		x, y = 2 + len(line) * simple_case.size[0], 2 + rows * simple_case.size[1]
		page_image.paste(simple_case, (x, y))
		page_image.paste(resized, (x + 2, y + 2), resized.convert("RGBA").split()[3])

		component = manual.recipes.item_component(item)
		if decorate is not None:
			decorate(index, component)
		if not config.high_resolution:
			component["text"] = MEDIUM_NONE_FONT
		line.append(component)
		if len(line) == columns:
			content += grid_row(line, config.left_padding)
			line = []
			rows += 1

	if line:
		if rows:
			line.append(MEDIUM_NONE_FONT * max(0, columns - len(line)))
		content += grid_row(line, config.left_padding)

	page_image = add_border(page_image, manual.images.get_border_color(), BORDER_SIZE)
	os.makedirs(f"{config.font_cache_path}/category", exist_ok=True)
	save_png(page_image, f"{config.font_cache_path}/category/{file_name}.png")
	return content


def sized_grid_page(
	manual: Manual, page: GridPage, file_name: str, items: list[str], decorate: Callable[[int, JsonDict], None] | None,
) -> list[TextComponent]:
	""" The grid of a page with its own icon size or gap.

	Every line starts half the grid left of the center and brings the pen back to it, so a grid wider than the dialog does not wrap.
	"""
	config, space = manual.config, manual.glyphs.add_space
	size, (gap_x, gap_y) = page.icon_size, page.icon_gap
	columns: int = max(1, min(page.columns or config.max_items_per_row, len(items)))
	width: int = columns * (size + gap_x) - gap_x
	icon_lines, row_lines = math.ceil(size / LINE_HEIGHT), math.ceil((size + gap_y) / LINE_HEIGHT)

	cases = sized_cases(manual, items, columns, size, (size + gap_x, row_lines * LINE_HEIGHT))
	margin: int = case_margin(size)
	cases_glyph: str = manual.images.register_full_page_glyph(cases, f"grid_{file_name}", ascent=margin - 2, height=cases.height // 2)
	cases_advance: int = glyph_advance(opaque_width(cases), 2)
	content: list[TextComponent] = [
		{"text": "", "font": config.font, "color": "white", "shadow_color": [0,0,0,0]},
		space(-(width // 2) - margin) + cases_glyph + space(width // 2 + margin - cases_advance) + "\n",
	]

	for first in range(0, len(items), columns):
		icons: list[TextComponent] = [space(-(width // 2))]
		blanks: list[TextComponent] = [space(-(width // 2))]
		row: list[str] = items[first:first + columns]
		for index, item in enumerate(row, start=first):
			component = manual.recipes.item_component(item)
			if decorate is not None:
				decorate(index, component)
			blank: JsonDict = {**component, "text": space(size)}
			if config.high_resolution:
				icon: str = manual.glyphs.allocate()
				manual.glyphs.add_provider(icon, f"{config.project_id}:font/high_res/{item}.png", ascent=7, height=size)
				icons += [{**component, "text": icon + space(-1)}, space(gap_x)]
			else:
				icons += [blank, space(gap_x)]
			blanks += [blank, space(gap_x)]

		# The blank copies make an icon clickable over its full height
		end: str = space(width // 2 - len(row) * (size + gap_x)) + "\n"
		content += [*icons, end, *copy.deepcopy([*blanks, end] * (icon_lines - 1)), "\n" * (row_lines - icon_lines)]
	return content


def case_margin(size: int) -> int:
	""" Pixels from the edges of the picture of :func:`sized_cases` to its first icon, room for the case around it and its border.

	The picture hangs from the line above the icons, 2 pixels of which are then below its top at an ascent of 0.
	"""
	return math.ceil(size / 16) + 2


def sized_cases(manual: Manual, items: list[str], columns: int, size: int, pitch: tuple[int, int]) -> Image.Image:
	""" The cases of a grid at 2 texture pixels per pixel, holding the icons too in low resolution.

	Args:
		pitch: Pixels from an icon to the next one, across and down.
	"""
	margin: int = case_margin(size)
	rows: int = max(1, math.ceil(len(items) / columns))
	cases = Image.new("RGBA", (2 * (2 * margin + (columns - 1) * pitch[0] + size), 2 * (2 * margin + (rows - 1) * pitch[1] + size)))

	# A case is 36 pixels wide for an icon of 32
	case = careful_resize(manual.images.load_simple_case_no_border(high_res=False), round(size * 2 * 36 / 32))
	inset: int = (case.width - 2 * size) // 2
	for index, item in enumerate(items):
		x, y = 2 * (margin + index % columns * pitch[0]), 2 * (margin + index // columns * pitch[1])
		cases.paste(case, (x - inset, y - inset))
		if not manual.config.high_resolution:
			icon = careful_resize(manual.load_item_texture(item), 2 * size).convert("RGBA")
			cases.paste(icon, (x, y), icon)
	return add_border(cases, manual.images.get_border_color(), BORDER_SIZE)


def grid_row(line: list[TextComponent], left_padding: int) -> list[TextComponent]:
	""" One row of the grid, written twice: once with the item glyphs, then again with each clickable cell blank, laid over them. """
	line = [SMALL_NONE_FONT * left_padding, *line]
	shown: list[TextComponent] = copy.deepcopy(line)
	for selected in line[1:]:
		if isinstance(selected, dict):
			selected["text"] = MEDIUM_NONE_FONT
	return [*shown, VERY_SMALL_NONE_FONT, "\n", *line, VERY_SMALL_NONE_FONT, "\n"]

