"""Smithing renderers: smithing_transform / smithing_trim."""

# ruff: noqa: E501
# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from typing import TYPE_CHECKING, ClassVar

from beet.core.utils import TextComponent
from stouputils.typing import JsonDict

from .....core.cls.recipes.recipe import SmithingTransformRecipe, SmithingTrimRecipe
from ...glyphs import INVISIBLE_ITEM_WIDTH, SMALL_NONE_FONT, VERY_SMALL_NONE_FONT
from ..hovers import smithing_hover
from ..registry import CraftRenderer, register_craft_renderer

if TYPE_CHECKING:
	from ..renderer import RecipeRenderer


class SmithingTransformRenderer(CraftRenderer):
	""" ``smithing_transform`` recipes (base + template + addition -> result). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (SmithingTransformRecipe.type,)
	name: ClassVar[str] = "Smithing Transform"

	def append_hover(self, r: RecipeRenderer, craft: JsonDict, hover: list[TextComponent]) -> None:
		""" Base / Template / Addition / Pattern hover lines. """
		smithing_hover(craft, hover)

	def render_body(self, r: RecipeRenderer, craft: JsonDict, name: str, content: list[TextComponent], result_component: JsonDict, page_font: str, use_dialog: bool, add_change_page_to_ingr: bool) -> None:
		""" Base, template and addition side by side, then the result after a gap, all within the width of a dialog line. """
		ingredients: list[JsonDict] = [r.item_component(craft[slot]) for slot in ("base", "template", "addition")]
		content.append("\n")
		for i in range(2):
			content.append(SMALL_NONE_FONT)
			for ingredient in ingredients:
				r.append_or_invisible(content, ingredient, i)
				content.append(VERY_SMALL_NONE_FONT)
			content.append(INVISIBLE_ITEM_WIDTH)
			r.append_or_invisible(content, result_component, i)
			content.append("\n")
		content.append("\n")


class SmithingTrimRenderer(SmithingTransformRenderer):
	""" ``smithing_trim`` recipes (no result item; its slot is shown empty). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (SmithingTrimRecipe.type,)
	name: ClassVar[str] = "Smithing Trim"

	def render_body(self, r: RecipeRenderer, craft: JsonDict, name: str, content: list[TextComponent], result_component: JsonDict, page_font: str, use_dialog: bool, add_change_page_to_ingr: bool) -> None:
		""" The row of a smithing transform, with a blank result. """
		super().render_body(r, craft, name, content, {"text": INVISIBLE_ITEM_WIDTH}, page_font, use_dialog, add_change_page_to_ingr)


register_craft_renderer(SmithingTransformRenderer())
register_craft_renderer(SmithingTrimRenderer())

