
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

	for owner, name in (("stardust", "awakened_forge"), ("stewbeet", "mining"), ("stewbeet", "growing_seeds")):
		display: JsonDict = ctx.data[owner].extra[f"unjank/recipe_category/{name}.json"].convert(JsonFile).data
		assert "menu_type" not in display
		assert all("slot" not in slot for slot in display["slots"].values())
		background = display["background"]
		path = background["texture"].replace(":textures/", ":").removesuffix(".png")
		assert ctx.assets.textures[path].image.size == (background["width"], background["height"])

	files = ctx.data[ns].extra
	forge = files["unjank/recipe/awakened_forge/forge_bow_0.json"].convert(JsonFile).data
	assert forge["category"] == "stardust:awakened_forge"
	category = ctx.data["stardust"].extra["unjank/recipe_category/awakened_forge.json"].convert(JsonFile).data
	for source in (category["icon"], *category["workstations"], forge["slots"]["forge"]["source"]):
		assert source["item"]["components"]["minecraft:item_model"] == "stardust:awakened_stardust"
	stacks = [forge["slots"][f"input_{i}"] for i in range(4)]
	assert [stack["count"] for stack in stacks] == [4, 64, 32, 1]
	assert stacks[0]["source"]["loot"] == [f"{ns}:i/powder"]
	assert stacks[1]["source"] == stacks[2]["source"] == {"type": "unjank:item", "item": {"id": "string", "count": 1}}
	assert forge["slots"]["result"]["source"]["loot"] == [f"{ns}:i/forge_bow"]

	ore = files["unjank/recipe/mining/ore.json"].convert(JsonFile).data["slots"]
	assert ore["input"]["source"]["loot"] == [f"{ns}:i/ore"]
	assert ore["context"]["source"]["item"]["id"] == "minecraft:iron_pickaxe"
	assert "2-6" in str(ore["context"])
	assert ore["result"]["source"]["loot"] == [f"{ns}:i/powder"]
	assert files["unjank/recipe/mining/gravel.json"].convert(JsonFile).data["slots"]["result"]["source"]["item"]["id"] == "flint"
	assert "unjank/recipe/mining/unknown.json" not in files

	seed = files["unjank/recipe/growing_seeds/seed_0.json"].convert(JsonFile).data["slots"]
	assert seed["input"]["source"]["loot"] == [f"{ns}:i/seed"]
	assert seed["context"]["source"]["item"]["id"] == "minecraft:diamond_block"
	for slot in (forge["slots"]["forge"], ore["context"], seed["context"]):
		hints = slot["source"]["item"]["components"]["minecraft:lore"]
		assert all(line["italic"] is False and line["color"] == "gray" for line in hints)
		assert hints[-1]["extra"][0]["color"] == "aqua"
	assert "2m 5s" in str(seed["context"]) and "0-4" in str(seed["context"])
	assert seed["result"] == {"source": {"type": "unjank:loot", "loot": [f"{ns}:i/powder"]}, "count": 1}
	diamond = files["unjank/recipe/growing_seeds/seed_1.json"].convert(JsonFile).data["slots"]["result"]
	assert diamond == {"source": {"type": "unjank:item", "item": {"id": "diamond", "count": 1}}, "count": 2}
	assert "unjank/recipe/growing_seeds/seed_2.json" not in files

