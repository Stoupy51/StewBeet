""" Which side of a custom block a cable or pipe touches, numbered as the energy and FluidCrafting libraries both number them. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Constants
DIRECTIONS: tuple[str, ...] = ("up", "down", "north", "south", "east", "west")
""" The directions in the order the libraries number them, each followed by its opposite. """

HORIZONTAL_FACINGS: tuple[tuple[str, str], ...] = (
	("north", "-45..45"), ("east", "45..135"), ("south", "135..-135"), ("west", "-135..-45")
)
""" Where a block's front points for each range of its `y_rotation`, clockwise, as the wrench turns it. """

RELATIVE_FACES: dict[str, int] = {"front": 0, "left": 1, "back": 2, "right": 3}
""" How many clockwise steps each side face is from the front, left and right as seen by a player facing the front. """


# Functions
def connection_refusals(tag: str, face: str, library: str, link: str) -> list[str]:
	""" The commands refusing a `link` on one face of the blocks with `tag`, for each way the block can face.

	Args:
		face:    `top`, `bottom`, or a key of `RELATIVE_FACES`.
		library: Namespace whose `<library>.data` objective holds the `#<link>.in` and `#<link>.out` scores.
		link:    `cable` for energy, `pipe` for FluidCrafting.

	>>> connection_refusals("a.solar", "top", "energy", "cable")
	['execute if entity @s[tag=a.solar] if score #cable.in energy.data matches 1 run scoreboard players set #cable.out energy.data 0']
	>>> [line.split(" matches ")[1][0] for line in connection_refusals("a.tank", "front", "fluid", "pipe")]
	['3', '5', '2', '4']
	"""
	refuse: str = f"run scoreboard players set #{link}.out {library}.data 0"
	if face in ("top", "bottom"):
		side: int = DIRECTIONS.index("up" if face == "top" else "down")
		return [f"execute if entity @s[tag={tag}] if score #{link}.in {library}.data matches {side ^ 1} {refuse}"]
	return [
		f"execute if entity @s[tag={tag},y_rotation={yaw}] if score #{link}.in {library}.data matches "
		f"{DIRECTIONS.index(HORIZONTAL_FACINGS[(turns + RELATIVE_FACES[face]) % 4][0]) ^ 1} {refuse}"
		for turns, (_, yaw) in enumerate(HORIZONTAL_FACINGS)
	]

