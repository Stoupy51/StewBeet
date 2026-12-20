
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

	Item(id="forge_bow", recipes=[AwakenedForgeRecipe(ingredients=[
		Ingr("powder", count=4), Ingr("minecraft:string", count=96), Ingr("minecraft:bow"),
	])])
	Block(id="ore", mining=Mining(level="iron"), no_silk_touch_drop=NoSilkTouchDrop(id="powder", count={"min": 2, "max": 6}))
	Block(id="gravel", no_silk_touch_drop="minecraft:flint")
	Block(id="unknown", no_silk_touch_drop=NoSilkTouchDrop(loot_table="other_pack:variable"))
	BlockAlternative(id="seed", growing_seed=GrowingSeed(
		texture_basename="seed", seconds=125, planted_on="minecraft:diamond_block",
		loots=[
			GrowingSeedLoot(id="powder", rolls={"type": "minecraft:uniform", "min": 0, "max": 4}),
			GrowingSeedLoot(id="minecraft:diamond", rolls=2),
			GrowingSeedLoot(id="other_pack:variable"),
		],
	))

	add_item_model_component()
	add_item_name_and_lore_if_missing()
	add_private_custom_data_for_namespace()
	add_smithed_ignore_vanilla_behaviours_convention()

