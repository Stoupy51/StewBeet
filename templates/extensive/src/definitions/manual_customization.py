
# Imports
from PIL import Image
from stewbeet import (
	BakedText,
	ButtonLayout,
	CategoryBrowserPage,
	CategoryPage,
	CraftingShapedRecipe,
	CustomPage,
	Ingr,
	ItemPage,
	Manual,
	Mem,
	Phase,
	SideGrid,
	TexturePage,
	get_manual,
)


# Showcase of the ingame_manual v2 extension API.
# Everything here is OPTIONAL: delete this file (and its pipeline entry) if you don't need it.
def main() -> None:
	""" Customize the in-game manual using the public ingame_manual v2 API.

	Call this after all items are defined (see src/setup_definitions.py).
	The manual itself is built later by the ``stewbeet.plugins.ingame_manual`` pipeline step,
	which applies the pages and hooks registered here.
	"""
	manual: Manual = get_manual()

	# 1) A free-form page right after the intro, whose body is any list of text components.
	# book_texture and home_texture, available on any page, replace "book.png" and "home.png" on this page only.
	textures_folder: str = Mem.ctx.meta["stewbeet"]["textures_folder"]
	manual.insert_page(
		CustomPage(
			anchor="welcome",  # Page id used for linking and ordering
			title="Welcome",
			body=[
				{"text": "Welcome to the Extensive Template!", "color": "black", "bold": True},
				{"text": "\n\nThis page was added with the public manual API\n(CustomPage + insert_page).", "color": "#505050"},
			],
			book_texture=f"{textures_folder}/manual/a_custom_book_page.png",
			home_texture=f"{textures_folder}/manual/home_for_welcome_page.png",
		),
		after="intro",  # After page with id "intro"
	)

	# 2) Insert a page whose body is a custom texture, with text baked into the image itself.
	#    Here the background is generated on the fly, but you can pass a PNG path instead.
	background = Image.new("RGBA", (256, 128), (30, 30, 46, 255))
	manual.insert_page(
		TexturePage(
			anchor="credits",
			title="Credits",
			background=background,
			baked_texts=[
				BakedText(text="Made with StewBeet", xy=(128, 38), font_size=20, color=(255, 255, 255, 255), align="center"),
				BakedText(text="ingame_manual v2", xy=(128, 70), font_size=14, color=(180, 180, 210, 255), align="center"),
				BakedText(
					text="Steel Ingot book art by yunaorin", xy=(128, 100), font_size=12, color=(180, 180, 210, 255), align="center",
				),
			],
			body=[{"text": "\n\n\n\n\n\n\nThe text above is baked into the page texture.", "color": "black"}],
			glyph_height=64,
			# Paddings nudge the centered texture by half their pixels: left_padding to the right, right_padding to the left.
			# The texture and its paddings must fit the 140px dialog body, or the line wraps.
			left_padding=10,
			# Any page can also hide its home button (prev/next layout is preserved)
			home_button=False,
		),
		after="welcome",
	)

	# 2b) A texture past 256 pixels is cut into tiles by itself: 1024x256 at glyph_height=32 is drawn 128 pixels wide.
	#     Its book is taller than book.png (256x282 is drawn 330 pixels tall), and the body is padded to it so it is not cut.
	manual.insert_page(
		TexturePage(
			anchor="banner",
			title="Banner",
			background=Image.new("RGBA", (1024, 256), (30, 30, 46, 255)),
			baked_texts=[
				BakedText(text="Wider than 256 pixels", xy=(512, 90), font_size=80, color=(255, 255, 255, 255), align="center"),
			],
			body=[{"text": "\n\n\n\n\nThis 1024x256 texture is cut into glyph tiles.", "color": "black"}],
			glyph_height=32,
			book_texture=Image.open(f"{textures_folder}/manual/a_custom_book_page.png").resize((256, 282), Image.Resampling.NEAREST),
		),
		after="credits",
	)

	# 3) Per-item hook: control where wiki buttons appear on every item page.
	def change_button_layout_for_steel_ingot(page: ItemPage, manual: Manual) -> None:
		if page.anchor == "item:steel_ingot":
			# The first 6 buttons go to a 2 column grid on the pink sticky note of the book art (see 3b), the others on the yellow one.
			# The side grid starts 4 lines lower and 10 pixels left of the main grid, then offset moves both right and down.
			page.button_layout = ButtonLayout(
				columns=4, max_buttons=42, position="after_recipe",
				side_grid=SideGrid(count=6, columns=2, gap=10, lines=4), offset=(9, 36),
			)
	manual.on_item_page(change_button_layout_for_steel_ingot)

	# 3b) Per-page layout, overriding item_layout and item_box_gap of beet.yml on a few pages.
	def change_item_layouts(page: ItemPage, manual: Manual) -> None:
		if page.anchor == "item:steel_nugget":
			# Only the box, although the nugget has a craft (still listed in the buttons below)
			page.layout = "item"
		elif page.anchor == "item:steel_block":
			# A negative gap pulls the craft 8 pixels back, over the blank left margin of its grid
			page.layout = "item+craft"
			page.box_gap = -8
		elif page.anchor == "item:steel_ingot":
			# The box centered on the photo and the craft on the CRAFTING frame of the book below:
			# both 8 pixels right and 4 lines down, the box 19 pixels left of the craft and 9 pixels higher than it
			page.layout = "item+craft"
			page.box_gap = 48
			page.content_offset = (-2, 36)
			page.box_offset = -9
			# The box already shows the result, so the grid is drawn without its own result slot
			page.show_result = False

			# Book art by yunaorin, 5 texture pixels per art pixel, shown at 6 so its CRAFTING frame holds the craft.
			# The book keeps book.png's 300 pixel width, so this 1200x1320 canvas, cut into tiles, draws it 330 pixels tall.
			art = Image.open(f"{textures_folder}/manual/book_item.png")
			book = Image.new("RGBA", (1200, 1320))
			book.paste(art.resize((art.width * 6 // 5, art.height * 6 // 5), Image.Resampling.NEAREST), (200, 36))
			page.book_texture = book

			# The art draws its own home tab, so the home button gets an invisible 16x16 texture.
			# Its one pixel, in the last column with an alpha of 1, keeps the button's width and click.
			home = Image.new("RGBA", (16, 16))
			home.putpixel((15, 15), (0, 0, 0, 1))
			page.home_texture = home
	manual.on_item_page(change_item_layouts)

	# 3c) A recipe with no custom item has no page of its own, so it shows on the page of an item of yours.
	#     A craft is the dict of a recipe object, with a result since it is not the item of the page.
	furnace = CraftingShapedRecipe(
		shape=["###", "# #", "###"], ingredients={"#": Ingr("minecraft:cobblestone")}, result=Ingr("minecraft:furnace"),
	).to_dict()
	def show_vanilla_crafts(page: ItemPage, manual: Manual) -> None:
		if page.anchor == "item:steel_block":
			# As a wiki button among the others, its recipe on hover
			page.crafts.append(furnace)
		elif page.anchor == "item:super_stone":
			# As the main recipe of the page
			page.main_craft = furnace
	manual.on_item_page(show_vanilla_crafts)

	# 3d) Every page takes content_offset (pixels right, whole lines down) for a bigger book texture; beet.yml sets it for all.
	#     The category pages are not item pages, so on_item_page never sees them: reach them once the pages exist.
	@manual.on(Phase.PREPARED)
	def tweak_category_pages(m: Manual) -> None: # pyright: ignore[reportUnusedFunction]
		browser = m.get_page("category_browser")
		if isinstance(browser, CategoryBrowserPage):
			browser.columns = 3
		for page in m.pages:
			if isinstance(page, (CategoryBrowserPage, CategoryPage)):
				page.content_offset = (10, 9)

	# 4) Phase hook: edit one specific item's page once the default pages exist.
	#    Hooks run during manual creation, so get_page_for_item() returns a real page here.
	@manual.on(Phase.PREPARED)
	def tweak_steel_block(m: Manual) -> None: # pyright: ignore[reportUnusedFunction]
		page = m.get_page_for_item("steel_block")
		if page is not None:
			page.transformers.append(
				lambda content, _m: [
					*content,
					{"text": "\nTip: steel is the backbone of this pack!", "color": "dark_gray","font": "minecraft:default"}
				]
			)

	# 5) Extra wiki buttons linking two pages: button_for_item() shows the other item's recipe on hover,
	# and link_button() only opens its page.
	@manual.on(Phase.PREPARED)
	def cross_link_pages(m: Manual) -> None: # pyright: ignore[reportUnusedFunction]
		stone = m.get_page_for_item("super_stone")
		painting = m.get_page_for_item("stewbeet_painting")
		if stone is None or painting is None:
			return

		# Show the painting's recipe on the super stone page (click -> painting page)
		painting_recipe_button = m.recipes.button_for_item("stewbeet_painting")
		if painting_recipe_button is not None:
			stone.extra_buttons.append(painting_recipe_button)

		# And link back: a button on the painting page opening the super stone page
		painting.extra_buttons.append(m.recipes.link_button("super_stone"))

