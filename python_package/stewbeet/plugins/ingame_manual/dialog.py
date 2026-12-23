"""Dialog generation, the manual's only output.

Each page already produces its own dialog body (see :mod:`~.pages.base`),
so the :class:`DialogEmitter` only wraps that body with the title (item sprite or text,
taken from the page) and the prev/home/next navigation row.
The page->item mapping comes from :class:`~.manual.Manual` pages. The manual is reachable through the
vanilla ``quick_actions`` dialog tag.
"""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

import math
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from beet import Advancement, Dialog, DialogTag, Texture
from beet.core.utils import TextComponent
from PIL import Image
from stouputils.typing import JsonDict

from ...core import (
	Mem,
	advancement_conditions,
	loot_condition,
	set_json_encoder,
	text_component_to_str,
	write_function,
	write_load_file,
)
from ...core.utils.text_component import item_id_to_text_component
from ..auto.text_renders.config import ICON_ID
from ..initialize.project_images import find_pack_png
from .glyphs import BOOK_FONT, HOME_FONT, NONE_FONT
from .pages.layout import BODY_PADDING, BODY_WIDTH, DEFAULT_ADVANCES, LINE_HEIGHT, count_lines

# Constants
DIALOG_ICON_HEIGHT: int = 12
""" On-screen height of the item icon framing a dialog title.

An atlas sprite rendered at 8 pixels; the glyph is a little taller so the icon carries next to the
title text without towering over it.
"""

BODY_LINES: int = 23
""" Lines a page body is padded to, enough to show the default book: the dialog cuts what hangs below its last line. """

SHOWN_BOOK_HEIGHT: int = 274
""" Pixels from the top of a book glyph to the end of a body of ``BODY_LINES`` lines. """

if TYPE_CHECKING:
	from .manual import Manual
	from .pages.base import Page


@dataclass(frozen=True, eq=False, slots=True)
class DialogEmitter:
	""" Builds one dialog per manual page plus the open-manual plumbing.

	``eq=False`` keeps identity semantics (the :class:`~.manual.Manual` reference would make
	field-based equality both meaningless and expensive).
	"""

	manual: Manual
	""" The manual whose rendered pages are emitted as dialogs. """

	def render_icon(self, item: str) -> JsonDict | None:
		""" The glyph component showing ``item``, or None when no image could be resolved for it.

		Resolved here rather than left to the later ``auto.text_renders`` pass, so the dialogs still
		show their icons when that plugin is not in the pipeline.

		Args:
			item: Item id, or the reserved ``ICON`` standing for the project logo.
		Returns:
			JsonDict | None: A glyph text component, or None to fall back to a sprite.
		"""
		from ..auto.text_renders import resolve_renders

		icon = resolve_renders({"render": item, "height": DIALOG_ICON_HEIGHT, "shadow_color": [0, 0, 0, 0]})
		return icon if isinstance(icon, dict) and "text" in icon else None

	def sprite_icon(self, sprite: str) -> JsonDict:
		""" A sprite icon component for ``sprite`` (atlas-aware for pack format >= 93). """
		icon: JsonDict = {"sprite": sprite, "shadow_color": [0, 0, 0, 0]}
		if Mem.ctx.data.pack_format is not None:
			pack_format = cast("int | tuple[int, ...]", Mem.ctx.data.pack_format)
			pack_format = pack_format[0] if isinstance(pack_format, tuple) else pack_format
			if pack_format >= 93:
				icon["atlas"] = "minecraft:items"
		return icon

	def add_icon(self, title: TextComponent, icon: JsonDict) -> TextComponent:
		""" Wrap a title between two copies of an icon component. """
		return ["", dict(icon), " ", {"text": text_component_to_str(title), "underlined": True}, " ", dict(icon)]

	def add_sprite(self, title: TextComponent, sprite: str) -> TextComponent:
		""" Wrap a title between two sprite icons (atlas-aware for pack format >= 93). """
		return self.add_icon(title, self.sprite_icon(sprite))

	def get_atlas_title(self, item: str) -> TextComponent:
		""" Build a dialog title with the item's icon if one is available, else its name.

		A render glyph is preferred: it keeps the full resolution of the iso render instead of the 16x16 the sprite atlas forces.
		An animated texture still goes through a sprite, since a baked glyph would freeze it on its first frame.
		"""
		ns: str = self.manual.config.project_id
		model = Mem.ctx.assets[ns].models.get(f"item/{item}")
		model_data: JsonDict = model.data if model else {}
		item_name: TextComponent = item_id_to_text_component(item)

		textures_values: list[str] = list(model_data.get("textures", {}).values())
		if len(textures_values) == 1 and "elements" not in model_data:
			sprite: str = textures_values[0]
			tns, path = sprite.split(":")
			texture_object = Mem.ctx.assets[tns].textures.get(path)
			if texture_object and texture_object.mcmeta:
				return self.add_sprite(item_name, sprite)

		icon: JsonDict | None = self.render_icon(item)
		if icon is not None:
			return self.add_icon(item_name, icon)

		# No render available: fall back to a sprite built from the iso render
		supposed_path: str = f"{self.manual.config.iso_renders_path}/{ns}/{item}.png"
		if os.path.exists(supposed_path):
			image: Image.Image = Image.open(supposed_path)
			if image.width > 16 or image.height > 16:
				image = image.resize((16, 16), Image.Resampling.LANCZOS)
			sprite_path: str = f"{ns}:item/dialog_sprite/{item}"
			Mem.ctx.assets.textures[sprite_path] = Texture(image)
			return self.add_sprite(item_name, sprite_path)
		return {**item_name, "underlined": True} if isinstance(item_name, dict) else {"text": str(item_name), "underlined": True}

	def emit(self) -> None:
		""" Generate per-page dialogs, the open-manual advancement, and the quick action. """
		manual = self.manual
		ns: str = manual.config.project_id
		dialog_ids: list[str] = [f"{ns}:{self.write_page_dialog(index, page)}" for index, page in enumerate(manual.pages_content)]

		# Open-manual detection (mode 1, or whenever a manual item exists)
		if manual.config.use_dialog != 2 or "manual" in Mem.definitions:
			write_load_file(
				f"\n# Opening manual detection\nscoreboard objectives add {ns}.open_manual minecraft.used:minecraft.written_book\n",
				prepend=True,
			)
			Mem.ctx.data[ns].advancements["technical/open_manual"] = set_json_encoder(Advancement({
				"criteria": {"requirement": {"trigger": "minecraft:tick", "conditions": {"player": advancement_conditions([
					loot_condition("minecraft:entity_scores", entity="this", scores={f"{ns}.open_manual": {"min": 1}})
				])}}},
				"rewards": {"function": f"{ns}:advancements/open_manual"},
			}), max_level=-1)
			write_function(f"{ns}:advancements/open_manual", f"""
# Revoke advancement and reset score
advancement revoke @s only {ns}:technical/open_manual
scoreboard players set @s {ns}.open_manual 0

# Show manual dialog if holding the manual
execute if items entity @s weapon.* *[custom_data~{{{ns}:{{manual:true}}}}] run dialog show @s {ns}:manual/page_1
""")

		# Register the manual into the vanilla quick actions tag
		Mem.ctx.data["minecraft"].dialogs_tags["quick_actions"] = set_json_encoder(
			DialogTag({"replace": False, "values": [f"{ns}:all_manual"]})
		)

		self.write_dialog_list(dialog_ids)

	def write_page_dialog(self, page_index: int, page: list[TextComponent]) -> str:
		""" Write the dialog of one page: its title, the navigation row, then its body padded to the lines of the tallest book.

		Minecraft centers a dialog, so the pages only start at the same place with as many lines each.
		It counts them with the body wrapped at the width of its widest line, which breaks a line going further and coming back.
		A last line as wide as the body prevents it.

		Returns:
			The dialog's path, without namespace.
		"""
		manual = self.manual
		page_obj: Page | None = manual.pages[page_index] if page_index < len(manual.pages) else None
		tallest_book: int = max(page.book_height for page in manual.pages)
		body_lines: int = BODY_LINES + math.ceil(max(0, tallest_book - SHOWN_BOOK_HEIGHT) / LINE_HEIGHT)
		width: int = page_obj.body_width if page_obj is not None else BODY_WIDTH
		padding: str = "\n" * max(1, body_lines - count_lines(page, width))
		widest_line: JsonDict = {"text": " " * (width // DEFAULT_ADVANCES[" "]), "font": "minecraft:default"}

		dialog_id: str = f"manual/page_{page_index + 1}"
		dialog: JsonDict = {
			"type": "minecraft:notice",
			"title": self.page_title(page_obj) or {"text": ""},
			"body": [
				{"type": "minecraft:plain_message", "contents": self.navigation_row(page_index, page_obj), "width": 400},
				{"type": "minecraft:plain_message", "contents": [*page, padding, widest_line], "width": width + 2 * BODY_PADDING},
			],
		}
		Mem.ctx.data[manual.config.project_id].dialogs[dialog_id] = set_json_encoder(Dialog(dialog), max_level=4)
		return dialog_id

	def page_title(self, page_obj: Page | None) -> TextComponent:
		""" A page's dialog title: the item sprite for an item page, else its title text, empty for neither. """
		if page_obj is not None and page_obj.item_id:
			return self.get_atlas_title(page_obj.item_id)
		if page_obj is not None and page_obj.title:
			return {"text": page_obj.title, "underlined": True}
		return ""

	def navigation_row(self, page_index: int, page_obj: Page | None) -> list[TextComponent]:
		""" The top of a page: the book background, then previous (left), home (middle, to the first page) and next (right).

		The home glyph shares NONE_FONT's advance to keep the layout, and a spacer on the second row extends its hit area.
		"""
		ns: str = self.manual.config.project_id
		page_count: int = len(self.manual.pages_content)
		prev_index: int = page_index - 1 if page_index > 0 else 0
		next_index: int = page_index + 1 if page_index + 1 < page_count else page_index
		home_event: JsonDict = {
			"click_event": {"action": "show_dialog", "dialog": f"{ns}:manual/page_1"},
			"hover_event": {"action": "show_text", "value": [{"text": "Go to first page"}]},
		}
		prev_event: JsonDict = {
			"click_event": {"action": "show_dialog", "dialog": f"{ns}:manual/page_{prev_index + 1}"},
			"hover_event": {"action": "show_text", "value": [{"text": "Go to previous page"}, f" ({prev_index + 1})"]},
		}
		next_event: JsonDict = {
			"click_event": {"action": "show_dialog", "dialog": f"{ns}:manual/page_{next_index + 1}"},
			"hover_event": {"action": "show_text", "value": [{"text": "Go to next page"}, f" ({next_index + 1})"]},
		}
		# Book background & home button: the page's own override glyphs if set, else the shared ones.
		book_font: str = page_obj.book_font if page_obj is not None and page_obj.book_font else BOOK_FONT
		home_font: str = page_obj.home_font if page_obj is not None and page_obj.home_font else HOME_FONT
		nav_contents: list[TextComponent] = [{"text": book_font + NONE_FONT * 3, "font": f"{ns}:manual", "color": "white"}]
		# No home button on the first page (it IS the home page) or when the page opts out.
		hide_home: bool = page_index == 0 or (page_obj is not None and not page_obj.home_button)
		for row in range(2):
			nav_contents.append({"text": "\n" + NONE_FONT * 3, **prev_event})
			if hide_home:
				# Keep the spacing but drop the button
				nav_contents.append({"text": NONE_FONT, "font": f"{ns}:manual", "color": "white"})
			else:
				nav_contents.append({
					"text": (home_font if row == 0 else NONE_FONT), "font": f"{ns}:manual", "color": "white", **home_event
				})
			nav_contents.append({"text": NONE_FONT * 3, **next_event})
		return nav_contents

	def write_dialog_list(self, dialog_ids: list[str]) -> None:
		""" The dialog listing every page, titled with the pack icon, as a render glyph when possible. """
		ns: str = self.manual.config.project_id
		title2: TextComponent = {"text": f"{Mem.ctx.project_name} Manual"}
		pack_png: str | None = find_pack_png()
		if pack_png is not None:
			icon: JsonDict | None = self.render_icon(ICON_ID)
			if icon is not None:
				title2 = self.add_icon(title2, icon)
			else:
				Mem.ctx.assets[ns].textures["item/dialog_sprite/pack_icon"] = Texture(source_path=pack_png)
				title2 = self.add_sprite(title2, f"{ns}:item/dialog_sprite/pack_icon")
		Mem.ctx.data[ns].dialogs["all_manual"] = set_json_encoder(Dialog({
			"type": "minecraft:dialog_list",
			"title": title2,
			"dialogs": dialog_ids,
			"exit_action": {"label": {"translate": "gui.back"}, "width": 200},
		}))

