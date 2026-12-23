
# Assertions for: stewbeet.plugins.ingame_manual

# Imports
from beet import Context
from stouputils.typing import JsonList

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
	assert cells_per_line(bodies["Category browser"]) == [1] * 7, "A gap of -14 must show 3 of an icon's 4 lines above the next"

	# The game ignores a click outside the body, and this grid of 34 pixels is moved by 60
	widths: list[int] = [dialog.data["body"][1]["width"] for name, dialog in ctx.data.dialogs.items() if "/page_" in name]
	assert sorted(widths) == [140] * 9 + [162], f"Only the page with a wide grid must have a wider body: {widths}"

	# A hook left by a failed build would run in the next one of `stewbeet watch`
	reset_build_state(ctx)
	assert Mem.manual is None, "A build must start without the manual of the previous one"


def cells_per_line(body: JsonList) -> list[int]:
	""" How many cells open another page on each line holding some. """
	cells: list[int] = [0]
	for part in body:
		cells[-1] += "click_event" in part
		text: str = part if isinstance(part, str) else part["text"]
		cells += [0] * text.count("\n")
	return [count for count in cells if count]

