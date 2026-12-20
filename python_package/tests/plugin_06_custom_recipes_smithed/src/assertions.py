
from beet import Context, JsonFile
from stouputils.typing import JsonDict


def beet_default(ctx: Context) -> None:
	ns: str = ctx.project_id
	category: JsonDict = ctx.data["smithed.crafter"].extra["unjank/recipe_category/crafter.json"].convert(JsonFile).data
	station: JsonDict = {
		"type": "unjank:item",
		"item": {"id": "minecraft:furnace", "components": {
			"minecraft:item_model": "smithed.crafter:table", "minecraft:item_name": "Heavy workbench",
		}},
	}
	assert category["icon"] == station
	assert category["workstations"] == [station]
	assert category["menu_type"] == "minecraft:generic_9x3"
	assert category["slots"]["grid_2_2"] == {"role": "input", "x": 37, "y": 37, "slot": 22}
	grid = [category["slots"][f"grid_{row}_{col}"]["slot"] for row in range(3) for col in range(3)]
	assert grid == [2, 3, 4, 11, 12, 13, 20, 21, 22]
	assert category["slots"]["result"] == {"role": "output", "x": 95, "y": 19}
	assert (category["background"]["width"], category["background"]["height"]) == (116, 54)
	assert ctx.assets.textures["stewbeet:gui/unjank/crafting"].image.size == (116, 54)
	assert "unjank/recipe_category/smithed_crafter.json" not in ctx.data["smithed"].extra

	shaped: JsonDict = ctx.data[ns].extra["unjank/recipe/crafter/shaped_custom_0.json"].convert(JsonFile).data
	assert shaped["category"] == "smithed.crafter:crafter"
	assert set(shaped["slots"]) == {"grid_0_0", "grid_0_2", "grid_1_1", "grid_2_0", "grid_2_2", "result"}
	assert shaped["slots"]["grid_1_1"]["source"] == {"type": "unjank:item", "item": {"id": "diamond", "count": 1}}
	assert shaped["slots"]["result"] == {"source": {"type": "unjank:loot", "loot": [f"{ns}:i/shaped_custom"]}, "count": 1}

	shapeless: JsonDict = ctx.data[ns].extra["unjank/recipe/crafter/shapeless_custom_0.json"].convert(JsonFile).data
	assert shapeless["category"] == "smithed.crafter:crafter"
	assert set(shapeless["slots"]) == {"grid_0_0", "grid_0_1", "grid_0_2", "result"}
	assert shapeless["slots"]["grid_0_0"]["source"] == {"type": "unjank:loot", "loot": [f"{ns}:i/shaped_custom"]}
	gear_loot = f"{ns}:recipes/other_pack/gear"
	assert shapeless["slots"]["grid_0_1"]["source"] == {"type": "unjank:loot", "loot": [gear_loot]}
	assert ctx.data.loot_tables[gear_loot].data["pools"][0]["entries"][0]["value"] == "other_pack:i/gear"
	assert shapeless["slots"]["grid_0_2"]["source"]["item"]["components"]["minecraft:item_model"] == "other_pack:plate"
	assert shapeless["slots"]["result"]["count"] == 3

	pulverizer: JsonDict = ctx.data["simplenergy"].extra["unjank/recipe_category/pulverizer.json"].convert(JsonFile).data
	assert pulverizer["workstations"] == [{"type": "unjank:loot", "loot": "#simplenergy:unjank/pulverizer"}]
	assert ctx.data.loot_tables_tags["simplenergy:unjank/pulverizer"].data["values"] == [
		{"id": "simplenergy:i/pulverizer", "required": False},
	]
	assert pulverizer["icon"]["items"] == [pulverizer["workstations"][0], {"type": "unjank:item", "item": {"id": "minecraft:furnace"}}]
	assert pulverizer["menu_type"] == "minecraft:generic_9x3"
	assert pulverizer["slots"] == {
		"input": {"role": "input", "x": 1, "y": 9, "slot": 0},
		"result": {"role": "output", "x": 61, "y": 9},
	}
	powder: JsonDict = ctx.data[ns].extra["unjank/recipe/pulverizer/powder_0.json"].convert(JsonFile).data
	assert powder == {"category": "simplenergy:pulverizer", "slots": {
		"input": {"source": {"type": "unjank:item", "item": {"id": "iron_ingot", "count": 1}}},
		"result": {"source": {"type": "unjank:loot", "loot": [f"{ns}:i/powder"]}, "count": 2},
	}}
	recycled: JsonDict = ctx.data[ns].extra["unjank/recipe/pulverizer/powder_1.json"].convert(JsonFile).data
	assert recycled["slots"]["result"] == {"source": {"type": "unjank:item", "item": {"id": "flint", "count": 1}}, "count": 4}

