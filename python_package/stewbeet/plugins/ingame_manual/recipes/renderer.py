"""The :class:`RecipeRenderer` dispatcher.

Builds craft content, item hover components and wiki buttons for a manual by delegating each recipe type
to its registered :class:`~.registry.CraftRenderer`. Keeps the shared prologue and button scaffolding;
the per-type layout/hover/glyph/image live under :mod:`.types`.
"""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import stouputils as stp
from beet.core.utils import TextComponent
from stouputils.typing import JsonDict

from ....core.__memory__ import Mem
from ....core.cls.items.block import Block
from ....core.cls.items.features import GrowingSeed, GrowingSeedLoot
from ....core.cls.items.item import Item
from ....core.cls.recipes.ingredients import Ingr
from ....core.cls.recipes.recipe import CraftingShapelessRecipe
from ....core.utils.text_component import item_id_to_name
from ..glyphs import MICRO_NONE_FONT, SMALL_NONE_FONT, WIKI_GROWING_SEED_FONT, WIKI_RESULT_OF_CRAFT_FONT
from ..refs import PageRef
from .buttons import WikiButtonRender
from .collection import collect_for_item, convert_shapeless_to_shaped
from .components import build_item_component, high_res_font_from_ingredient
from .grid import GRID_END_PAD, invisible_copy
from .registry import get_craft_renderer

if TYPE_CHECKING:
	from ..config import ManualConfig
	from ..glyphs import GlyphAllocator
	from ..images import GlyphImageBuilder
	from ..manual import Manual


# Recipe collection caches consumers for the current definitions on the renderer.
@dataclass(eq=False, slots=True)
class RecipeRenderer:
	""" Dispatcher: delegates per-type rendering to the registry, owns the shared scaffolding.

	``eq=False`` keeps identity semantics: this class and :class:`~..manual.Manual` reference
	each other, so field-based equality would recurse.
	"""

	manual: Manual
	""" The owning :class:`~..manual.Manual` instance. """

	consumer_index_cache: tuple[dict[str, Item], dict[str, list[tuple[str, JsonDict]]]] | None = field(
		default=None, init=False, repr=False
	)
	""" Memoized (definitions, consumer index) pair used by :func:`~.collection.collect_for_item`.

	Keyed on the definitions dict identity so watch rebuilds and later definition changes get a fresh index.
	One renderer exists per manual build, hence caching it here. """

	@property
	def config(self) -> ManualConfig:
		""" Shortcut to the manual's :class:`~..config.ManualConfig`. """
		return self.manual.config

	@property
	def glyphs(self) -> GlyphAllocator:
		""" Shortcut to the manual's :class:`~..glyphs.GlyphAllocator`. """
		return self.manual.glyphs

	@property
	def images(self) -> GlyphImageBuilder:
		""" Shortcut to the manual's :class:`~..images.GlyphImageBuilder`. """
		return self.manual.images

	# --- delegated helpers ---
	def item_component(
		self,
		ingredient: str | Ingr,
		only_those_components: list[str] | None = None,
		count: int = 1,
		add_change_page: bool = True,
	) -> JsonDict:
		""" Build a hoverable/clickable text component for an ingredient. """
		return build_item_component(self, ingredient, only_those_components, count, add_change_page)

	def high_res_font_from_ingredient(self, ingredient: str | Ingr, count: int = 1) -> str:
		""" Generate the high-res glyph for an ingredient. """
		return high_res_font_from_ingredient(self, ingredient, count)

	def collect_for_item(self, name: str, item_obj: Item, definitions_as_objects: dict[str, Item]) -> list[JsonDict]:
		""" Gather an item's own recipes, otherside crafts, and mining drops (deduped). """
		return collect_for_item(self, name, item_obj, definitions_as_objects)

	@staticmethod
	def append_or_invisible(content: list[TextComponent], component: JsonDict, i: int) -> None:
		""" Append ``component`` on the first row, an invisible-width copy on the second. """
		content.append(component if i == 0 else invisible_copy(component))

	# --- main craft content ---
	def render_main(
		self, craft: JsonDict, name: str, page_font: str, in_lore: bool = False, show_result: bool = True
	) -> list[TextComponent]:
		""" Build the full text-component layout for a single craft shown on a page.

		``show_result=False`` draws a crafting grid without its result slot, in high resolution only.
		"""
		craft_type = craft["type"]
		content: list[TextComponent] = [{"text": "", "font": self.config.font, "color": "white"}]

		if craft_type == "crafting_shapeless":
			craft = convert_shapeless_to_shaped(craft)
			craft_type = "crafting_shaped"
		if not show_result:
			craft = {**craft, "hide_result": True}

		renderer = get_craft_renderer(craft_type)
		if renderer is None:
			return content

		# static_glyph runs on the still-original craft (matters for awakened forge 3x3 vs 3x4)
		if self.config.high_resolution:
			page_font = renderer.static_glyph(craft)
		use_dialog: bool = self.config.use_dialog > 0 and not in_lore

		if craft_type == "stardust_awakened_forge":
			craft = convert_shapeless_to_shaped(craft)
			craft["type"] = "stardust_awakened_forge"

		titled = item_id_to_name(name) + "\n"
		content.append({"text": titled, "font": "minecraft:default", "color": "black", "underlined": True})
		padding: str = MICRO_NONE_FONT if use_dialog else ""
		trailing: str = GRID_END_PAD if use_dialog and craft.get("hide_result") else ""
		content.append(SMALL_NONE_FONT + padding + page_font + trailing + "\n")

		renderer.build_image(self, name, page_font, craft)

		result_count = craft.get("result_count", 1)
		add_change_page_to_ingr: bool = False
		if not craft.get("result"):
			result_component = self.item_component(name, count=result_count, add_change_page=False)
			add_change_page_to_ingr = True
		else:
			add_change_page_to_ingr = Ingr(craft["result"]).to_id(add_namespace=False) == name
			result_component = self.item_component(craft["result"], count=result_count, add_change_page=not add_change_page_to_ingr)
		result_component["text"] = MICRO_NONE_FONT + result_component["text"]

		renderer.render_body(self, craft, name, content, result_component, page_font, use_dialog, add_change_page_to_ingr)
		return content

	# --- wiki button building ---
	def render_button(self, craft: JsonDict, name: str, index: int = 0) -> WikiButtonRender:
		""" Build a single wiki button (hover + icon + deferred target) for a craft.

		``index`` makes the low-resolution recipe image filename stable/unique per button.
		"""
		craft_for_button: JsonDict = convert_shapeless_to_shaped(craft) if craft["type"] == CraftingShapelessRecipe.type else craft
		hover_text: list[TextComponent] = self.craft_preview(craft_for_button, name, index)

		# Recipe type title + per-ingredient hover lines (delegated to the renderer)
		renderer = get_craft_renderer(craft["type"])
		if renderer is not None and renderer.name:
			hover_text.append({"text": f"\n{renderer.name}", "color": "yellow"})
		if renderer is not None:
			renderer.append_hover(self, craft, hover_text)

		glyph = WIKI_RESULT_OF_CRAFT_FONT if "result" not in craft else self.images.wiki_result_icon(name, craft)
		priority: int | None = craft.get("manual_priority")
		button = WikiButtonRender(glyph=glyph, hover=hover_text, priority=1 if priority is None else priority)
		self.target_button(button, craft, name)
		return button

	def craft_preview(self, craft: JsonDict, name: str, index: int) -> list[TextComponent]:
		""" The start of a button's hover: the craft's glyph in low resolution, its page content in high resolution. """
		if self.config.high_resolution:
			from ..glyphs import HOVER_EQUIVALENTS
			from ..optimizer import remove_events
			craft_content: list[TextComponent] = self.render_main(craft, name, "", in_lore=True)
			craft_content = [craft_content[0], *craft_content[2:]]
			remove_events(craft_content)
			for k, v in HOVER_EQUIVALENTS.items():
				if isinstance(craft_content[1], str):
					craft_content[1] = craft_content[1].replace(k, v)
			return [{"text": ""}, craft_content]

		breaklines: int = max(2, max(len(craft["shape"]), len(craft["shape"][0]))) if "shape" in craft else 3
		craft_font = self.glyphs.allocate()
		btn_renderer = get_craft_renderer(craft["type"])
		if btn_renderer is not None:
			btn_renderer.build_image(self, name, craft_font, craft, output_name=f"{name}_{index + 1}")
		return [
			{"text": ""},
			{"text": craft_font + "\n\n" * breaklines, "font": self.config.font, "color": "white"},
		]

	@staticmethod
	def target_button(button: WikiButtonRender, craft: JsonDict, name: str) -> None:
		""" Point a button at the page of what the craft makes, or of its single ingredient when it makes the page's item.

		A craft with no result is one using the page's item, drawn blue.
		"""
		craft_result: str = "" if "result" not in craft else Ingr(craft["result"]).to_id(add_namespace=False)
		if craft_result and craft_result != name:
			if craft_result in Mem.definitions:
				button.target = PageRef(item=craft_result)
			return
		button.blue_craft = craft_result == ""
		craft_ingredient: str = RecipeRenderer.single_ingredient(craft)
		if craft_ingredient and craft_ingredient in Mem.definitions and craft_ingredient != name:
			button.target = PageRef(item=craft_ingredient)

	@staticmethod
	def single_ingredient(craft: JsonDict) -> str:
		""" The id of a craft's only ingredient, empty when it has several.

		>>> RecipeRenderer.single_ingredient({"ingredients": {"X": {"item": "minecraft:stick"}}})
		'stick'
		"""
		if craft.get("ingredient"):
			return Ingr(craft["ingredient"]).to_id(add_namespace=False)
		ingredients = craft.get("ingredients")
		if not ingredients:
			return ""
		if stp.is_generic_instance(ingredients, list[stp.JsonDict]) and len(ingredients) == 1:
			return Ingr(ingredients[0]).to_id(add_namespace=False)
		if stp.is_generic_instance(ingredients, stp.JsonDict) and len(ingredients) == 1:
			return Ingr(next(iter(ingredients.values()))).to_id(add_namespace=False)
		return ""

	# --- cross-page buttons (add another item's recipe/link to any page's extra_buttons) ---
	def button_for_item(self, item_id: str, index: int = 0) -> WikiButtonRender | None:
		""" Build the wiki button of another item's craft, linking to that item's page.

		Use it to cross-link related pages, e.g. show the Starlight Infuser's recipe button on
		the Stardust Pillar page. ``index`` selects which of the item's crafts to render (same
		order as its own page). Returns None (with a warning) if the item has no such craft.
		"""
		obj = self.manual.object_for(item_id)
		if obj is None:
			stp.warning(f"button_for_item: no item '{item_id}' in the definitions")
			return None

		page = self.manual.get_page_for_item(item_id)
		crafts: list[JsonDict] = page.crafts if page is not None and page.crafts \
			else self.collect_for_item(item_id, obj, self.manual.definitions_as_objects)
		if not 0 <= index < len(crafts):
			stp.warning(f"button_for_item: no craft at index {index} for '{item_id}' ({len(crafts)} available)")
			return None

		button = self.render_button(crafts[index], item_id, index)
		if button.target is None:  # crafts producing the item itself get no target on their own page
			button.target = PageRef(item=item_id)
		return button

	def link_button(self, item_id: str, hover: TextComponent | None = None, craft_type: str = "page_link") -> WikiButtonRender:
		""" Build a wiki button that simply links to another item's page (no recipe).

		The icon shows the item in a wiki slot; ``hover`` defaults to its name plus a click hint.
		``craft_type`` picks the slot background: ``"source_link"`` is the grey one of the seeds and containers an item comes from.
		"""
		ingr = Ingr(item_id)
		glyph: str = self.images.wiki_result_icon(item_id, {"type": craft_type, "result": ingr})
		if hover is None:
			hover = [{"text": ingr.to_name(), "color": "yellow"}, {"text": "\nClick to open this page", "color": "gray"}]
		return WikiButtonRender(glyph=glyph, hover=hover, target=PageRef(item=item_id), is_info=True)

	# --- growing seed info button (button-only pseudo, built from block metadata) ---
	def growing_seed_button(self, item_obj: Item) -> WikiButtonRender | None:
		""" Build an info button describing a block's :class:`GrowingSeed` drops, if any. """
		if not isinstance(item_obj, Block) or not item_obj.growing_seed:
			return None
		seed: GrowingSeed = item_obj.growing_seed

		hover: list[TextComponent] = [{"text": "Growing Seed", "color": "yellow"}]
		planted = str(seed.planted_on).replace("minecraft:", "").replace("_", " ").title()
		hover.append({"text": "\n- Planted on: ", "color": "gray"})
		hover.append({"text": planted, "color": "gray"})
		minutes, secs = divmod(int(seed.seconds), 60)
		grow_time = f"{minutes}m {secs}s" if minutes else f"{secs}s"
		hover.append({"text": "\n- Grow time: ", "color": "gray"})
		hover.append({"text": grow_time, "color": "gray"})

		if isinstance(seed.loots, str):
			hover.append({"text": "\n- Drops: variable (loot table)", "color": "gray"})
			first_loot_id: str = ""
		else:
			hover.append({"text": "\n- Drops:", "color": "gray"})
			hover += [line for loot in seed.loots for line in self.drop_lines(loot)]
			first_loot_id = next((loot.id for loot in seed.loots if ":" not in loot.id), "")

		# Icon: growing seed wiki glyph; link to the first internal loot's page if any
		target: PageRef | None = PageRef(item=first_loot_id) if first_loot_id else None
		return WikiButtonRender(glyph=WIKI_GROWING_SEED_FONT, hover=hover, target=target, priority=1, is_info=True)

	@staticmethod
	def drop_lines(loot: GrowingSeedLoot) -> list[TextComponent]:
		""" The hover lines describing one drop of a growing seed: how many, of what, and what Fortune adds. """
		rolls = loot.rolls
		rolls_str = (f"{rolls.get('min', 1)}-{rolls.get('max', 1)}" if isinstance(rolls, dict) else str(rolls))
		loot_name = item_id_to_name(loot.id.split(":")[-1]) if ":" not in loot.id else Ingr(loot.id).to_name()
		lines: list[TextComponent] = [{"text": f"\n  - x{rolls_str} ", "color": "gray"}, {"text": loot_name, "color": "gray"}]
		if not loot.fortune:
			return lines
		# binomial_with_bonus_count: each Fortune level, and each 'extra' base try, is one 'probability' chance of one more item
		extra: int = loot.fortune.get("extra", 0)
		chance: str = f"{loot.fortune.get('probability', 0) * 100:g}%"
		fortune_text = f" ({chance} chance of +1 per Fortune level"
		if extra:
			fortune_text += f", +{extra} base tr{'ies' if extra > 1 else 'y'}"
		return [*lines, {"text": fortune_text + ")", "color": "dark_gray"}]

