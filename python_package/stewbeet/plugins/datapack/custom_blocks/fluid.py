""" Registers the custom blocks with fluid settings in the FluidCrafting library, and refuses pipes on their blocked faces.

The settings sit under `fluid_block` because FluidCrafting reads `custom_data.fluid` as the fluid an item holds.
A block whose `custom_data.fluid_block` has `max_storage` is a tank, any other one a pipe:

.. code-block:: python

	{"fluid_block": {"max_storage": [8000], "io": {"up": 1, "down": -1}, "transfer": 100, "blocked_faces": ["front"]}}
	{"fluid_block": {"transfer": 100}}
"""
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
from stouputils.typing import JsonDict

from ....core.__memory__ import Mem
from ....core.cls.block_functions import BlockFunctions
from ....core.cls.items.item import Item
from ....core.utils.io import write_function
from .faces import connection_refusals


# Functions
def write_fluid(ns: str) -> None:
	""" Register every placeable custom block whose `custom_data` has `fluid_block`, and refuse pipes on its `blocked_faces`. """
	fluid_blocks: dict[str, JsonDict] = {
		item: fluid for item, data in Mem.definitions.items()
		if (fluid := Item.from_dict(data, item).components.get("custom_data", {}).get("fluid_block", {}))
		and BlockFunctions(item).place_secondary in Mem.ctx.data.functions
	}
	if not fluid_blocks:
		return

	for item, fluid in fluid_blocks.items():
		write_fluid_calls(BlockFunctions(item), fluid)

	refusals: list[str] = [
		line for item, fluid in fluid_blocks.items()
		for face in fluid.get("blocked_faces", []) for line in connection_refusals(f"{ns}.{item}", face, "fluid", "pipe")
	]
	if refusals:
		write_function(f"{ns}:calls/fluid/pipe_can_connect", "\n".join(refusals) + "\n", tags=["fluid:v1/pipe_can_connect"])


def write_fluid_calls(funcs: BlockFunctions, fluid: JsonDict) -> None:
	""" Register one custom block with FluidCrafting, as a tank when it has `max_storage`, as a pipe otherwise.

	Args:
		fluid: `transfer`, and for a tank `max_storage` (one capacity per fluid slot, 4 at most)
			and `io` (direction to a bitmask of slots, positive to accept, negative to expel).
	"""
	if "max_storage" not in fluid:
		write_function(funcs.destroy, "# FluidCrafting\nfunction fluid:v1/api/break_pipe\n", prepend = True)
		write_function(funcs.place_secondary, f"""
# Fluid part
tag @s add fluid.pipe
scoreboard players set @s fluid.transfer_rate {fluid["transfer"]}
function fluid:v1/api/init_pipe
""")
		return

	scores: list[str] = [
		f"scoreboard players set @s fluid.max_storage.{slot} {capacity}" for slot, capacity in enumerate(fluid["max_storage"])
	]
	scores += [f"scoreboard players set @s fluid.io.{direction} {slots}" for direction, slots in fluid.get("io", {}).items()]
	score_lines: str = "\n".join(scores)
	write_function(funcs.destroy, "# FluidCrafting\nfunction fluid:v1/api/break_tank\n", prepend = True)
	write_function(funcs.place_secondary, f"""
# Fluid part
tag @s add fluid.tank
scoreboard players set @s fluid.transfer_rate {fluid["transfer"]}
{score_lines}
function fluid:v1/api/init_tank
""")

