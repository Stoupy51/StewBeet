
# Assertions for: stewbeet.plugins.custom_recipes (furnace NBT handler)

# Imports
from stewbeet import Context, JsonDict, JsonFile


# Main entry point
def beet_default(ctx: Context) -> None:
	ns: str = ctx.project_id

	# Vanilla recipe files in furnace_nbt_recipes namespace
	# Smelting: raw_iron -> smelted_bar
	smelting_recipe: str = "vanilla_items/smelting__tns_smelted_bar"
	assert smelting_recipe in ctx.data["furnace_nbt_recipes"].recipes, \
		f"Expected smelting vanilla recipe: {smelting_recipe}"
	smelting_data: JsonDict = ctx.data["furnace_nbt_recipes"].recipes[smelting_recipe].data
	assert smelting_data.get("type") == "minecraft:smelting", \
		"smelting recipe must have type minecraft:smelting"
	assert smelting_data.get("cookingtime") == 200, \
		"smelting cookingtime must be 200"
	assert smelting_data["ingredient"] == "minecraft:raw_iron"

	# Second smelting into smelted_bar, from iron_ore: its key keeps the ingredient name
	ore_smelting_recipe: str = "vanilla_items/smelting__iron_ore__tns_smelted_bar"
	assert ore_smelting_recipe in ctx.data["furnace_nbt_recipes"].recipes, \
		f"Expected a second smelting vanilla recipe keyed by its ingredient: {ore_smelting_recipe}"
	assert ctx.data["furnace_nbt_recipes"].recipes[ore_smelting_recipe].data["ingredient"] == "minecraft:iron_ore"
	assert ctx.data["furnace_nbt_recipes"].recipes[ore_smelting_recipe].data["result"] == smelting_data["result"]

	# Blasting: raw_iron -> smelted_bar
	blasting_recipe: str = "vanilla_items/blasting__tns_smelted_bar"
	assert blasting_recipe in ctx.data["furnace_nbt_recipes"].recipes, \
		f"Expected blasting vanilla recipe: {blasting_recipe}"
	blasting_data: JsonDict = ctx.data["furnace_nbt_recipes"].recipes[blasting_recipe].data
	assert blasting_data.get("type") == "minecraft:blasting", \
		"blasting recipe must have type minecraft:blasting"
	assert blasting_data.get("cookingtime") == 200, \
		"blasting cookingtime must be written doubled, a blast furnace gets its speed from its fuel"

	# Smoking: beef -> smoked_food
	smoking_recipe: str = "vanilla_items/smoking__tns_smoked_food"
	assert smoking_recipe in ctx.data["furnace_nbt_recipes"].recipes, \
		f"Expected smoking vanilla recipe: {smoking_recipe}"
	smoking_data: JsonDict = ctx.data["furnace_nbt_recipes"].recipes[smoking_recipe].data
	assert smoking_data.get("type") == "minecraft:smoking", \
		"smoking recipe must have type minecraft:smoking"
	assert smoking_data.get("cookingtime") == 200, \
		"smoking cookingtime must be written doubled, a smoker gets its speed from its fuel"

	for kind in ("smelting", "blasting", "smoking"):
		assert ctx.data.function_tags[f"furnace_nbt_recipes:v1/{kind}_recipes"].data["values"] == [
			f"{ns}:calls/furnace_nbt_recipes/{kind}_recipes"
		]
	assert "vanilla_crafted" in ctx.data[ns].recipes
	assert f"{ns}:calls/smithed_crafter/apply_recipe" in ctx.data.functions, \
		"the recipe must work in the Smithed Crafter another pack brings"
	assert not any(path.startswith("unjank/recipe/crafter/") for path in ctx.data[ns].extra)
	assert "unjank/recipe_category/crafter.json" not in ctx.data["smithed.crafter"].extra
	assert "unjank/recipe_category/pulverizer.json" not in ctx.data["simplenergy"].extra

	# Before 26.4 the library has no category of its own, so the pack declares them
	assert f"{ns}:calls/furnace_nbt_recipes/unjank" in ctx.data.functions
	for kind, recipe, ingredient, result in (
		("smelting", "smelted_bar_0", "raw_iron", "smelted_bar"),
		("smelting", "smelted_bar_2", "iron_ore", "smelted_bar"),
		("blasting", "smelted_bar_1", "raw_iron", "smelted_bar"),
		("smoking", "smoked_food_0", "beef", "smoked_food"),
	):
		assert f"unjank/recipe_category/{kind}.json" in ctx.data["furnace_nbt_recipes"].extra
		assert ctx.data[ns].extra[f"unjank/recipe/{kind}/{recipe}.json"].convert(JsonFile).data == {
			"category": f"furnace_nbt_recipes:{kind}", "slots": {
				"input": {"source": {"type": "unjank:item", "item": {"id": ingredient, "count": 1}}},
				"result": {"source": {"type": "unjank:loot", "loot": [f"{ns}:i/{result}"]}, "count": 1},
			},
		}

