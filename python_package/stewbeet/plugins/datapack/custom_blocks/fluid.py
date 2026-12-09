"""Registers the custom blocks with fluid settings in the fluid crafting library, and refuses pipes on their blocked faces. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
from stouputils.typing import JsonDict

from ....core.__memory__ import Mem
from ....core.cls.block_functions import BlockFunctions
from ....core.cls.items.item import Item
from ....core.utils.io import write_function, write_load_file

# Constants
FLUID_DIRECTIONS: tuple[str, ...] = ("up", "down", "north", "south", "east", "west")
""" The directions in the order the fluid crafting library numbers them, each followed by its opposite. """

HORIZONTAL_FACINGS: tuple[tuple[str, str], ...] = (
	("north", "-45..45"), ("east", "45..135"), ("south", "135..-135"), ("west", "-135..-45")
)
""" Where a tank's front points for each range of its `y_rotation`, clockwise, as the wrench turns it. """

RELATIVE_FACES: dict[str, int] = {"front": 0, "left": 1, "back": 2, "right": 3}
""" How many clockwise steps each side face is from the front, left and right as seen by a player facing the front. """

# Functions
def write_fluid(ns: str) -> None:
	""" Register every placeable custom block whose `custom_data` has `fluid`, and refuse pipes on its `blocked_faces`. """
	fluid_blocks: dict[str, JsonDict] = {
		item: fluid for item, data in Mem.definitions.items()
		if (fluid := Item.from_dict(data, item).components.get("custom_data", {}).get("fluid", {}))
		and BlockFunctions(item).place_secondary in Mem.ctx.data.functions
	}
	if not fluid_blocks:
		return

	for item, fluid in fluid_blocks.items():
		write_fluid_calls(BlockFunctions(item), fluid, ns)

	refusals: list[str] = [
		line for item, fluid in fluid_blocks.items()
		for face in fluid.get("blocked_faces", []) for line in pipe_refusals(f"{ns}.{item}", face)
	]
	if refusals:
		write_function(f"{ns}:calls/fluid/pipe_can_connect", "\n".join(refusals) + "\n", tags=["fluid:v1/pipe_can_connect"])


def write_fluid_calls(funcs: BlockFunctions, fluid: JsonDict, ns: str) -> None:
	""" Register one custom block with the fluid library, as a pipe or a tank/machine. """
	if "transfer" in fluid and "max_storage.0" not in fluid:
		write_function(funcs.destroy, "# Datapack fluid\nfunction fluid:v1/api/break_pipe\n", prepend = True)
		write_function(funcs.place_secondary, f"""
#Indicates entity is a pipe that should connect tanks.
tag @s add fluid.pipe
#Caps how much fluid can be pump in/out of a tank, and how much fluid a pipe network can handle.
scoreboard players set @s fluid.transfer_rate {fluid["transfer"]}

#Call on a new pipe to initialize its connections
function fluid:v1/api/init_pipe
""")
		return
	if "max_storage.0" in fluid:
		# A tank/machine
		write_function(funcs.destroy, "# Datapack fluid\nfunction fluid:v1/api/break_tank\n", prepend = True)
		write_function(funcs.place_secondary, f"""
#Indicates entity should store fluids.
tag @s add fluid.tank
#Indicates how much fluid is stored in each of the 4 fluid slots.
scoreboard players set @s fluid.storage.0 {fluid.get("storage.0", 0)}
scoreboard players set @s fluid.storage.1 {fluid.get("storage.1", 0)}
scoreboard players set @s fluid.storage.2 {fluid.get("storage.2", 0)}
scoreboard players set @s fluid.storage.3 {fluid.get("storage.3", 0)}

#Indicates how much fluid can be stored in each of the 4 fluid slots. Set to 0 to disable that slot.
scoreboard players set @s fluid.max_storage.0 {fluid.get("max_storage.0", 0)}
scoreboard players set @s fluid.max_storage.1 {fluid.get("max_storage.1", 0)}
scoreboard players set @s fluid.max_storage.2 {fluid.get("max_storage.2", 0)}
scoreboard players set @s fluid.max_storage.3 {fluid.get("max_storage.3", 0)}

#Postive numbers accept fluids, negative numbers expell fluid
scoreboard players set @s fluid.io.up {fluid.get("fluid.io.up", 0)}
scoreboard players set @s fluid.io.down {fluid.get("fluid.io.down", 0)}
scoreboard players set @s fluid.io.north {fluid.get("fluid.io.north", 0)}
scoreboard players set @s fluid.io.south {fluid.get("fluid.io.south", 0)}
scoreboard players set @s fluid.io.west {fluid.get("fluid.io.west", 0)}
scoreboard players set @s fluid.io.east {fluid.get("fluid.io.east", 0)}

#Caps how much fluid can be pump in/out of a tank, and how much fluid a pipe network can handle.
scoreboard players set @s fluid.transfer_rate {fluid["transfer"]}

#Call on a new tank to initialize its connections
function fluid:v1/api/init_tank
""")








def pipe_refusals(tag: str, face: str) -> list[str]:
	""" The commands refusing a pipe on one face of the tanks with `tag`, for each way the tank can face.

	Args:
		face: `top`, `bottom`, or a key of `RELATIVE_FACES`.

	>>> pipe_refusals("a.solar", "top")
	['execute if entity @s[tag=a.solar] if score #pipe.in fluid.data matches 1 run scoreboard players set #pipe.out fluid.data 0']
	>>> [line.split(" matches ")[1][0] for line in pipe_refusals("a.generator", "front")]
	['3', '5', '2', '4']
	"""
	refuse: str = "run scoreboard players set #pipe.out fluid.data 0"
	if face in ("top", "bottom"):
		side: int = FLUID_DIRECTIONS.index("up" if face == "top" else "down")
		return [f"execute if entity @s[tag={tag}] if score #pipe.in fluid.data matches {side ^ 1} {refuse}"]
	return [
		f"execute if entity @s[tag={tag},y_rotation={yaw}] if score #pipe.in fluid.data matches "
		f"{FLUID_DIRECTIONS.index(HORIZONTAL_FACINGS[(turns + RELATIVE_FACES[face]) % 4][0]) ^ 1} {refuse}"
		for turns, (_, yaw) in enumerate(HORIZONTAL_FACINGS)
	]