
# Imports
from zipfile import ZipFile

from beet import Context

from stewbeet import *


# Main entry point
def beet_default(ctx: Context):
	Item(id="test_dep_item", base_item="minecraft:iron_ingot", manual_category="misc")
	add_item_model_component()
	add_item_name_and_lore_if_missing()
	add_private_custom_data_for_namespace()
	add_smithed_ignore_vanilla_behaviours_convention()

	# A library made for an older version of the game
	libs = ctx.directory / ".beet_cache/test_libs/datapack"
	libs.mkdir(parents=True, exist_ok=True)
	with ZipFile(libs / "fluid.zip", "w") as library:
		library.writestr("pack.mcmeta", '{"pack": {"description": "Fluid", "pack_format": 81}}')
		library.writestr("data/fluid/function/enumerate.mcfunction", "say fluid\n")

