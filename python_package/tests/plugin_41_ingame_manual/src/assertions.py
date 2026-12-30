
# Assertions for: stewbeet.plugins.ingame_manual

# Imports
from beet import Context
from stouputils.typing import JsonDict, JsonList

from stewbeet import Mem
from stewbeet.plugins.ingame_manual.pages.layout import count_lines
from stewbeet.plugins.initialize import reset_build_state


# Main entry point
def beet_default(ctx: Context):
	bodies: dict[str, JsonList] = {
		dialog.data["title"]["text"]: dialog.data["body"][1]["contents"]
		for name, dialog in ctx.data.dialogs.items() if "/page_" in name
	}

	# The text of the first page wraps, and the 300 visible pixels of one book are 26 more than the usual 23 lines show
	lines: dict[str, int] = {title: count_lines(body) for title, body in bodies.items()}
	assert len(lines) == 10 and set(lines.values()) == {26}, f"Every page must be as tall as the others: {lines}"

	# Each row of a grid is written twice, the items then their clickable cells
	assert cells_per_line(bodies["Many"]) == [3, 3, 2, 2], "category:Many must follow its own columns"
	assert cells_per_line(bodies["Single"]) == [1, 1]

	# Pages with their own icon size write an icon once, on the line its top is in: 3 lines per row, the second icon 10 pixels higher
	browser: list[str] = "".join("X" if "click_event" in part else text_of(part) for part in bodies["Category browser"]).split("\n")
	assert [index for index, line in enumerate(browser) if "X" in line] == [1, 2], f"Icons are on the wrong lines: {browser}"

	# The game ignores a click outside the body, and this grid of 34 pixels is moved by 60
	widths: list[int] = [dialog.data["body"][1]["width"] for name, dialog in ctx.data.dialogs.items() if "/page_" in name]
	assert sorted(widths) == [140] * 9 + [162], f"Only the page with a wide grid must have a wider body: {widths}"

	# The template of a custom recipe type has one character for the pages and one for the hovers, whatever the crafts using it
	providers: JsonList = ctx.assets.fonts["tns:manual"].data["providers"]
	press: list[JsonDict] = [provider for provider in providers if provider.get("file") == "tns:font/page/recipe_test_press.png"]
	assert [provider["ascent"] for provider in press] == [4, 1], f"The template is registered with the wrong ascents: {press}"
	on_page, in_hover = ("".join(provider["chars"]) for provider in press)
	assert on_page in "".join(text_of(part) for part in bodies["Alone"]), "The page of a pressed item must draw the template"
	for title in ("Alone", "Many 0"):
		assert in_hover in str(bodies[title]), f"The hovers of {title} must draw the template at their own height"

	# A hook left by a failed build would run in the next one of `stewbeet watch`
	reset_build_state(ctx)
	assert Mem.manual is None, "A build must start without the manual of the previous one"


def cells_per_line(body: JsonList) -> list[int]:
	""" How many cells open another page on each line holding some. """
	cells: list[int] = [0]
	for part in body:
		cells[-1] += "click_event" in part
		cells += [0] * text_of(part).count("\n")
	return [count for count in cells if count]


def text_of(part: str | JsonDict) -> str:
	return part if isinstance(part, str) else part["text"]

