
# Imports
from dataclasses import dataclass

from beet import Context
from PIL import Image

from stewbeet import *


# A machine of the pack, with its own recipe type
@dataclass(kw_only=True)
class PressRecipe(RecipeBase):
	ingredient: Ingr
	type: str = "test_press"


class PressRenderer(LinearRenderer):
	types = ("test_press",)
	name = "Press"
	template = Image.new("RGBA", (188, 110), (255, 0, 0, 255))


# Main entry point
def beet_default(ctx: Context):
	for number in range(5):
		Item(id=f"many_{number}", manual_category="many")
	Item(id="alone", manual_category="single", recipes=[PressRecipe(ingredient=Ingr("many_0"))])
	register_craft_renderer(PressRenderer())
	add_item_name_and_lore_if_missing()
	add_private_custom_data_for_namespace()

	@get_manual().on(Phase.PREPARED)
	def lay_out(manual: Manual) -> None: # pyright: ignore[reportUnusedFunction]
		many = manual.get_page("category:Many")
		assert isinstance(many, CategoryPage)
		many.columns = 3
		many.content_offset = (-10, 27)
		browser = manual.get_page("category_browser")
		assert isinstance(browser, CategoryBrowserPage)
		browser.columns = 1
		browser.icon_size = 34
		browser.icon_gap = (8, -14)
		browser.icon_offsets = {1: (0, -10)}
		browser.content_offset = (60, 0)

		# Drawn 300 pixels wide and 375 tall, the last 75 being transparent
		book = Image.new("RGBA", (1024, 1280))
		book.paste((255, 0, 0, 255), (0, 0, 1024, 1024))
		manual.get_page("item:alone").book_texture = book

