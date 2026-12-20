
# Imports
from beet import Context, JsonFile

from stewbeet import *


# Main entry point
def beet_default(ctx: Context):
	# Item with a recognisable name: the lang plugin must create a translate entry for it
	ring = Item(
		id="gold_ring",
		base_item="minecraft:gold_ingot",
		manual_category="misc",
		components={
			"item_name": {"text": "Gold Ring", "color": "gold"},
			"lore": [{"text": "A shiny ring", "italic": True, "color": "gray"}],
		},
	)

	# Item that relies on add_item_name_and_lore_if_missing for auto name generation
	Item(
		id="copper_wire",
		base_item="minecraft:copper_ingot",
		manual_category="misc",
	)

	add_item_model_component()
	add_item_name_and_lore_if_missing()
	add_private_custom_data_for_namespace()
	add_smithed_ignore_vanilla_behaviours_convention()

	icon = {"id": "minecraft:gold_ingot", "components": {"minecraft:lore": ring.components["lore"]}}
	ctx.data[ctx.project_id].extra["unjank/recipe/ring.json"] = JsonFile({
		"category": "tns:crafting",
		"slots": {"input": {"source": {"type": "unjank:item", "item": icon}}},
	})

