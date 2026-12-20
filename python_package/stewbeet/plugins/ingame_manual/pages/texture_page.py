"""A page whose body is a custom background texture, optionally with text baked into it.

This is the feature that lets developers ship "different textures for different pages and the text/descriptions on the texture itself":
supply a background image (path or PIL image) and a list of :class:`~..images.BakedText` drawn onto it via PIL.
The composited image is registered as a single full-page glyph; optional Minecraft ``body`` components can be added underneath (e.g.
clickable links).
"""

# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from beet.core.utils import TextComponent
from PIL import Image

from ....core.__memory__ import Mem
from ..images import BakedText
from .base import Page

if TYPE_CHECKING:
	from ..manual import Manual


# Hooks can replace the background and adjust the glyph offsets before baking.
@dataclass(kw_only=True, slots=True)
class TexturePage(Page):
	""" A full-texture page with optional baked-in text and trailing MC components. """
	background: str | Image.Image = ""
	""" Background image path, or a ready PIL image. """
	baked_texts: list[BakedText] = field(default_factory=list[BakedText])
	""" Texts drawn onto the background with PIL. """
	body: list[TextComponent] = field(default_factory=list[TextComponent])
	""" Optional MC text shown under the texture. """
	glyph_ascent: int = 1
	""" Y offset of the page texture bitmap. """
	glyph_height: int = 131
	""" Size of the page texture bitmap. """
	left_padding: int = 0
	""" Invisible pixels emitted before the texture glyph, shifting it right by half the padding since the dialog centers the line. """
	right_padding: int = 0
	""" Invisible pixels emitted after the texture glyph, shifting it left by half the padding since the dialog centers the line. """

	def build(self, manual: Manual) -> list[TextComponent]:
		""" Composite the background + baked texts, register it as a glyph (a grid of them past 256 pixels), append the body. """
		config = manual.config
		if isinstance(self.background, str):
			Mem.used_textures.add(self.background)  # the file is re-encoded under a new name, mark the source as used
			bg = Image.open(self.background)
		else:
			bg = self.background
		composited = manual.images.bake_text_onto(bg, self.baked_texts) if self.baked_texts else bg.convert("RGBA")

		glyph_name = self.anchor.replace(":", "_").replace(" ", "_").lower()
		page_font = manual.images.register_full_page_glyph(composited, glyph_name, ascent=self.glyph_ascent, height=self.glyph_height)
		spacer = manual.images.invisible_spacer
		page_text: str = spacer(self.left_padding) + page_font + spacer(self.right_padding)

		# Neutral base (default font, no shadow) so the developer body keeps its own font;
		# only the page-texture glyph is drawn in the manual font. The title is shown by the dialog itself.
		content: list[TextComponent] = [{"text": "", "shadow_color": [0,0,0,0]}]
		content.append({"text": page_text + "\n", "font": config.font, "color": "white"})
		content += list(self.body)
		return content

