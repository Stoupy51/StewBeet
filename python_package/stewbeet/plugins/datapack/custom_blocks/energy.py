""" Registers the custom blocks with energy settings in the energy library, and refuses cables on their blocked faces. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
from stouputils.typing import JsonDict

from ....core.__memory__ import Mem
from ....core.cls.block_functions import BlockFunctions
from ....core.cls.items.item import Item
from ....core.utils.io import write_function, write_load_file
from .faces import connection_refusals


# Functions
def write_energy(ns: str) -> None:
	""" Register every placeable custom block whose `custom_data` has `energy`, and refuse cables on its `blocked_faces`. """
	energy_blocks: dict[str, JsonDict] = {
		item: energy for item, data in Mem.definitions.items()
		if (energy := Item.from_dict(data, item).components.get("custom_data", {}).get("energy", {}))
		and BlockFunctions(item).place_secondary in Mem.ctx.data.functions
	}
	if not energy_blocks:
		return

	write_load_file(f"\n# Score for energy usage or generation\nscoreboard objectives add {ns}.energy_rate dummy\n", prepend = True)
	for item, energy in energy_blocks.items():
		write_energy_calls(BlockFunctions(item), energy, ns)

	refusals: list[str] = [
		line for item, energy in energy_blocks.items()
		for face in energy.get("blocked_faces", []) for line in connection_refusals(f"{ns}.{item}", face, "energy", "cable")
	]
	if refusals:
		write_function(f"{ns}:calls/energy/cable_can_connect", "\n".join(refusals) + "\n", tags=["energy:v1/cable_can_connect"])


def write_energy_calls(funcs: BlockFunctions, energy: JsonDict, ns: str) -> None:
	""" Register one custom block with the energy library, as a cable, a machine or a battery. """
	if "transfer" in energy:
		write_function(funcs.destroy, "# Datapack Energy\nfunction energy:v1/api/break_cable\n", prepend = True)
		write_function(funcs.place_secondary, f"""
tag @s add energy.cable
scoreboard players set @s energy.transfer_rate {energy["transfer"]}
function energy:v1/api/init_cable
""")
		return

	write_function(funcs.destroy, "# Datapack Energy\nfunction energy:v1/api/break_machine\n", prepend = True)
	if "usage" in energy or "generation" in energy:
		write_function(funcs.place_secondary, f"""
# Energy part
tag @s add energy.{"send" if "generation" in energy else "receive"}
scoreboard players set @s {ns}.energy_rate {energy.get("usage", energy.get("generation", 0))}
scoreboard players set @s energy.max_storage {energy["max_storage"]}
scoreboard players operation @s energy.transfer_rate = @s energy.max_storage
scoreboard players add @s energy.storage 0
scoreboard players add @s energy.change_rate 0
function energy:v1/api/init_machine
""")
		return

	# A battery
	write_function(funcs.place_secondary, f"""
# Energy part
tag @s add {ns}.battery_switcher
tag @s add energy.receive
tag @s add energy.send
data remove storage {ns}:temp energy
data modify storage {ns}:temp energy set from entity @p[tag={ns}.placer] SelectedItem.components."minecraft:custom_data".energy
execute unless data storage {ns}:temp energy run data modify storage {ns}:temp energy set from entity @p[tag={ns}.placer] equipment.offhand.components."minecraft:custom_data".energy
execute store result score @s energy.max_storage run data get storage {ns}:temp energy.max_storage
execute store result score @s energy.storage run data get storage {ns}:temp energy.storage
scoreboard players operation @s energy.transfer_rate = @s energy.max_storage
function energy:v1/api/init_machine
""")  # noqa: E501

