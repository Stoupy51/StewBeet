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
from ..paths import template_path
from .base import Page
from .layout import BODY_WIDTH, LINE_BASELINE, LINE_HEIGHT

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
	""" Pixels between two icons, across and down. A row and its gap take whole lines of text (9 pixels), rounded up.
	Negative to bring the icons closer than their own size. """
	icon_offsets: dict[int, tuple[int, int]] = field(default_factory=dict[int, tuple[int, int]])
	""" Pixels moving an icon right and down from its place in the grid, by its index on the page (0 is the first icon). """

	@property
	def row_lines(self) -> int:
		""" Lines of text a row and its gap take, with its own icon size or gap. """
		return max(1, math.ceil((self.icon_size + self.icon_gap[1]) / LINE_HEIGHT))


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
	if (page.icon_size, page.icon_gap, page.icon_offsets) != (ICON_SIZE, ICON_GAP, {}):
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
		page_image.paste(simple_case, (2 + len(line) * simple_case.size[0], 2 + rows * simple_case.size[1]))
		component = manual.recipes.item_component(item)
		if decorate is not None:
			decorate(index, component)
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
	""" The grid of a page with its own icon size, gap or offsets.

	Every line brings the pen back to the center it starts from, so the grid never wraps.
	"""
	config, space = manual.config, manual.glyphs.add_space
	size: int = page.icon_size
	columns: int = max(1, min(page.columns or config.max_items_per_row, len(items)))
	places: list[tuple[int, int]] = icon_places(page, len(items), columns)
	left: int = -((columns * (size + page.icon_gap[0]) - page.icon_gap[0]) // 2)
	reach: int = max((max(-left - x, left + x + size) for x, _ in places), default=0)
	page.body_width = max(BODY_WIDTH, 2 * (reach + abs(page.resolve_content_offset(manual)[0])))

	# The first line, which holds the cases, is above the grid
	icons_end: int = max((y + size for _, y in places), default=0)
	lines: list[list[TextComponent]] = [[] for _ in range(1 + math.ceil(icons_end / LINE_HEIGHT))]
	pens: list[int] = [0] * len(lines)
	if places:
		lines[0].append(cases_drawn_from(manual, f"grid_{file_name}", places, size, left))
	for index, (item, (x, y)) in enumerate(zip(items, places, strict=True)):
		component = manual.recipes.item_component(item)
		if decorate is not None:
			decorate(index, component)
		line: int = max(0, 1 + y // LINE_HEIGHT)
		icon: str = manual.glyphs.allocate()
		ascent: int = LINE_BASELINE + (line - 1) * LINE_HEIGHT - y
		manual.glyphs.add_provider(icon, f"{config.project_id}:font/high_res/{item}.png", ascent=ascent, height=size)
		lines[line] += [space(left + x - pens[line]), {**component, "text": icon + space(-1)}]
		pens[line] = left + x + size

	content: list[TextComponent] = [{"text": "", "font": config.font, "color": "white", "shadow_color": [0,0,0,0]}]
	for line_content, pen in zip(lines, pens, strict=True):
		content += [*line_content, space(-pen) + "\n" if pen else "\n"]
	return content


def icon_places(page: GridPage, count: int, columns: int) -> list[tuple[int, int]]:
	""" The pixels from the top left of the grid to each icon, a row and its gap taking whole lines of text.

	>>> icon_places(GridPage(anchor="demo", icon_size=16, icon_gap=(4, 2), icon_offsets={2: (1, -5)}), count=3, columns=2)
	[(0, 0), (20, 0), (1, 13)]
	>>> icon_places(GridPage(anchor="demo", icon_size=16, icon_offsets={0: (0, -19)}), count=1, columns=1)
	Traceback (most recent call last):
	ValueError: demo: an icon is 19 pixels above the grid, 18 at most for its size: lower the page with content_offset
	"""
	across, down = page.icon_size + page.icon_gap[0], page.row_lines * LINE_HEIGHT
	offsets = [page.icon_offsets.get(index, (0, 0)) for index in range(count)]
	places = [(x + index % columns * across, y + index // columns * down) for index, (x, y) in enumerate(offsets)]

	# Minecraft rejects the whole font when a glyph stands higher above its baseline than its own height
	highest: int = page.icon_size + LINE_HEIGHT - LINE_BASELINE
	top: int = min((y for _, y in places), default=0)
	if -top > highest:
		message = f"an icon is {-top} pixels above the grid, {highest} at most for its size: lower the page with content_offset"
		raise ValueError(f"{page.anchor}: {message}")
	return places


def cases_drawn_from(manual: Manual, name: str, places: list[tuple[int, int]], size: int, left: int) -> str:
	""" The characters drawing a case around each icon from the line above the grid, the pen ending where it started.

	Args:
		left: Pixels from the pen to the left of the grid.
	"""
	# Room around the icons for their case, 36 pixels wide for an icon of 32, and its border
	margin: int = math.ceil(size / 16) + 2
	first_x, first_y = (min(axis) - margin for axis in zip(*places, strict=True))
	last_x, last_y = (max(axis) + size + margin for axis in zip(*places, strict=True))
	cases = Image.new("RGBA", (2 * (last_x - first_x), 2 * (last_y - first_y)))
	case = careful_resize(Image.open(template_path("simple_case_no_border.png")), round(size * 2 * 36 / 32))
	inset: int = (case.width - 2 * size) // 2
	for x, y in places:
		cases.paste(case, (2 * (x - first_x) - inset, 2 * (y - first_y) - inset))
	cases = add_border(cases, manual.images.get_border_color(), BORDER_SIZE)

	space = manual.glyphs.add_space
	ascent: int = LINE_BASELINE - LINE_HEIGHT - first_y
	glyph: str = manual.images.register_full_page_glyph(cases, name, ascent=ascent, height=cases.height // 2)
	return space(left + first_x) + glyph + space(-left - first_x - glyph_advance(opaque_width(cases), 2))


def grid_row(line: list[TextComponent], left_padding: int) -> list[TextComponent]:
	""" One row of the grid, written twice: once with the item glyphs, then again with each clickable cell blank, laid over them. """
	line = [SMALL_NONE_FONT * left_padding, *line]
	shown: list[TextComponent] = copy.deepcopy(line)
	for selected in line[1:]:
		if isinstance(selected, dict):
			selected["text"] = MEDIUM_NONE_FONT
	return [*shown, VERY_SMALL_NONE_FONT, "\n", *line, VERY_SMALL_NONE_FONT, "\n"]

