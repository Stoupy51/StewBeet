"""Shaped (and shapeless) crafting renderer."""

# ruff: noqa: E501
# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from typing import TYPE_CHECKING, ClassVar

from beet.core.utils import TextComponent
from stouputils.typing import JsonDict

from ...glyphs import (
	INVISIBLE_ITEM_WIDTH,
	MICRO_NONE_FONT,
	NONE_FONT,
	SHAPED_2X2_FONT,
	SHAPED_2X2_GRID_FONT,
	SHAPED_3X3_FONT,
	SHAPED_3X3_GRID_FONT,
	SMALL_NONE_FONT,
	VERY_SMALL_NONE_FONT,
)
from ..grid import GRID_END_PAD, append_grid, centred_shape, invisible_copy, pad_short_grid, place_result_beside
from ..hovers import ingredients_hover
from ..registry import CraftRenderer, register_craft_renderer

if TYPE_CHECKING:
	from ..renderer import RecipeRenderer


class ShapedRenderer(CraftRenderer):
	""" crafting_shaped / crafting_shapeless (shapeless is converted to shaped before rendering). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = ("crafting_shaped", "crafting_shapeless")
	name: ClassVar[str] = ""  # crafting recipes show no hover title

	def static_glyph(self, craft: JsonDict) -> str:
		""" 3x3 or 2x2 grid template glyph depending on the craft's shape. """
		big: bool = len(craft["shape"]) == 3 or len(craft["shape"][0]) == 3
		if craft.get("hide_result"):
			return SHAPED_3X3_GRID_FONT if big else SHAPED_2X2_GRID_FONT
		return SHAPED_3X3_FONT if big else SHAPED_2X2_FONT

	def append_hover(self, r: RecipeRenderer, craft: JsonDict, hover: list[TextComponent]) -> None:
		""" Count + list every grid ingredient. """
		ingredients_hover(craft, hover)

	def render_body(self, r: RecipeRenderer, craft: JsonDict, name: str, content: list[TextComponent], result_component: JsonDict, page_font: str, use_dialog: bool, add_change_page_to_ingr: bool) -> None:
		""" Lay the ingredient grid out over the crafting-table template, then place the result. """
		is_small_craft: bool = len(craft["shape"]) <= 2 and all(len(x) <= 2 for x in craft["shape"])
		shape: list[str] = centred_shape(craft["shape"])
		formatted_ingredients: dict[str, JsonDict] = {k: r.item_component(v) for k, v in craft["ingredients"].items()}
		result_beside: bool = not craft.get("hide_result")
		filler: str | None = (NONE_FONT * 2 if result_beside else GRID_END_PAD) if use_dialog else None
		append_grid(content, shape, formatted_ingredients, filler, columns=2 if is_small_craft else 3, small=is_small_craft, result_beside=result_beside)
		if result_beside and is_small_craft:
			self.place_small_result(content, shape, result_component, use_dialog)
		elif result_beside:
			place_result_beside(content, shape, result_component, use_dialog, gap_end=SMALL_NONE_FONT * 2, full_width=3)
		elif not is_small_craft:
			pad_short_grid(content, shape, full_width=3)

	@staticmethod
	def place_small_result(content: list[TextComponent], shape: list[str], result_component: JsonDict, use_dialog: bool) -> None:
		""" Put the result of a 2x2 grid right of its rows, on the line of the first row's blank half and the one below. """
		offset_1 = 3 - len(shape[0])
		break_line_pos = content.index("\n", content.index("\n") + 1)
		content.insert(break_line_pos, (INVISIBLE_ITEM_WIDTH * offset_1))
		content.insert(break_line_pos + 1, result_component)
		if use_dialog:
			content.insert(break_line_pos + 2, VERY_SMALL_NONE_FONT + MICRO_NONE_FONT)
			break_line_pos += 1

		len_2 = len(shape[1]) if len(shape) > 1 else 0
		if len_2 == 0:
			content.insert(break_line_pos + 2, "\n" + SMALL_NONE_FONT)
		break_line_pos = content.index("\n", break_line_pos + 3)
		content.insert(break_line_pos, (INVISIBLE_ITEM_WIDTH * (3 - len_2)))
		content.insert(break_line_pos + 1, invisible_copy(result_component))
		if use_dialog:
			content.insert(break_line_pos + 2, VERY_SMALL_NONE_FONT + MICRO_NONE_FONT)


register_craft_renderer(ShapedRenderer())

