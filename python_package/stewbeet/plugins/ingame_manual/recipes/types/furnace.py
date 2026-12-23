"""Furnace-family renderers: smelting / blasting / smoking / campfire cooking."""

# ruff: noqa: E501
# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from typing import TYPE_CHECKING, ClassVar

from beet.core.utils import TextComponent
from stouputils.typing import JsonDict

from .....core.cls.recipes.recipe import BlastingRecipe, CampfireCookingRecipe, SmeltingRecipe, SmokingRecipe
from ...glyphs import FURNACE_FONT, INVISIBLE_ITEM_WIDTH, MICRO_NONE_FONT, SMALL_NONE_FONT, VERY_SMALL_NONE_FONT
from ..registry import CraftRenderer, register_craft_renderer

if TYPE_CHECKING:
	from ..renderer import RecipeRenderer


class FurnaceBase(CraftRenderer):
	""" Shared layout and glyph for all furnace recipes (uses the default single-ingredient hover). """
	__slots__ = ()

	def static_glyph(self, craft: JsonDict) -> str:
		""" The furnace template glyph (same for the whole furnace family). """
		return FURNACE_FONT

	def render_body(self, r: RecipeRenderer, craft: JsonDict, name: str, content: list[TextComponent], result_component: JsonDict, page_font: str, use_dialog: bool, add_change_page_to_ingr: bool) -> None:
		""" Ingredient on top of the furnace, result on the output slot. """
		formatted_ingredient: JsonDict = r.item_component(craft["ingredient"], add_change_page=add_change_page_to_ingr)
		for i in range(2):
			content.append(SMALL_NONE_FONT)
			r.append_or_invisible(content, formatted_ingredient, i)
			content.append("\n")
		for i in range(2):
			content.append(SMALL_NONE_FONT * 4 + INVISIBLE_ITEM_WIDTH * 2)
			r.append_or_invisible(content, result_component, i)
			if use_dialog:
				content.append(VERY_SMALL_NONE_FONT + MICRO_NONE_FONT)
			content.append("\n")
		content.append("\n\n")


class SmeltingRenderer(FurnaceBase):
	""" ``smelting`` recipes (regular furnace). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (SmeltingRecipe.type,)
	name: ClassVar[str] = "Smelting"


class BlastingRenderer(FurnaceBase):
	""" ``blasting`` recipes (blast furnace). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (BlastingRecipe.type,)
	name: ClassVar[str] = "Blasting"


class SmokingRenderer(FurnaceBase):
	""" ``smoking`` recipes (smoker). """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (SmokingRecipe.type,)
	name: ClassVar[str] = "Smoking"


class CampfireRenderer(FurnaceBase):
	""" ``campfire_cooking`` recipes. """
	__slots__ = ()
	types: ClassVar[tuple[str, ...]] = (CampfireCookingRecipe.type,)
	name: ClassVar[str] = "Campfire Cooking"


register_craft_renderer(SmeltingRenderer())
register_craft_renderer(BlastingRenderer())
register_craft_renderer(SmokingRenderer())
register_craft_renderer(CampfireRenderer())

