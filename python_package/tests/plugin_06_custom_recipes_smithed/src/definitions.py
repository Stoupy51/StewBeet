
# Imports
from beet import Context

from stewbeet import *


# Main entry point
def beet_default(ctx: Context) -> None:
	ExternalItem(id="other_pack:gear", custom_data_predicate={"other_pack": {"gear": True}}, loot_table="other_pack:i/gear")
	ExternalItem(
		id="other_pack:plate", custom_data_predicate={"other_pack": {"plate": True}},
		components={"item_model": "other_pack:plate"},
	)

	# Item with a 3x3 shaped recipe (requires Smithed Crafter)
	Item(
		id="shaped_custom",
		base_item="minecraft:stick",
		manual_category="misc",
		recipes=[
			CraftingShapedRecipe(
				category="misc",
				shape=["X X", " Y ", "X X"],
				ingredients={
					"X": Ingr("minecraft:stone"),
					"Y": Ingr("minecraft:diamond"),
				},
			)
		],
	)

	Item(
		id="powder",
		base_item="minecraft:gunpowder",
		recipes=[
			PulverizingRecipe(ingredient=Ingr("minecraft:iron_ingot"), result_count=2),
			PulverizingRecipe.from_dict({
				"ingredient": Ingr("powder"), "result": Ingr("minecraft:flint"), "result_count": {"min": 4, "max": 6},
			}),
		],
	)

	# Item with a shapeless recipe that uses two different custom-data ingredients
	Item(
		id="shapeless_custom",
		base_item="minecraft:iron_nugget",
		manual_category="misc",
		recipes=[
			CraftingShapelessRecipe(
				category="misc",
				ingredients=[
					Ingr("shaped_custom"),   # custom item ingredient
					Ingr("other_pack:gear"),
					Ingr("other_pack:plate"),
				],
				result_count=3,
			)
		],
	)

	add_item_model_component()
	add_item_name_and_lore_if_missing()
	add_private_custom_data_for_namespace()
	add_smithed_ignore_vanilla_behaviours_convention()

