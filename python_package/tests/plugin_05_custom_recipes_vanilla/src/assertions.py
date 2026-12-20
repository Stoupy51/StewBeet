
# Assertions for: stewbeet.plugins.custom_recipes (vanilla handler)

# Imports
from stewbeet import Context, JsonDict


# Main entry point
def beet_default(ctx: Context):
	ns: str = ctx.project_id

	# Shaped recipe
	# The recipe file is stored under the namespace with the short key (no namespace prefix)
	assert "shaped_item" in ctx.data[ns].recipes, \
		"shaped_item must have a vanilla recipe file"
	shaped_data: JsonDict = ctx.data[ns].recipes["shaped_item"].data
	assert shaped_data.get("type") == "minecraft:crafting_shaped", \
		"shaped_item recipe must be of type crafting_shaped"
	assert "pattern" in shaped_data, \
		"shaped recipe must contain a pattern"
	assert "key" in shaped_data, \
		"shaped recipe must contain ingredient keys"
	# 2x2 pattern: two rows of "XX"
	assert shaped_data["pattern"] == ["XX", "XX"], \
		"shaped_item pattern must be [['XX', 'XX']]"

	# Shapeless recipe
	assert "shapeless_item" in ctx.data[ns].recipes, \
		"shapeless_item must have a vanilla recipe file"
	shapeless_data: JsonDict = ctx.data[ns].recipes["shapeless_item"].data
	assert shapeless_data.get("type") == "minecraft:crafting_shapeless", \
		"shapeless_item recipe must be of type crafting_shapeless"
	assert "ingredients" in shapeless_data, \
		"shapeless recipe must list ingredients"

	# Stonecutting recipe
	assert "stone_slab" in ctx.data[ns].recipes, \
		"stone_slab must have a vanilla recipe file"
	stonecutting_data: JsonDict = ctx.data[ns].recipes["stone_slab"].data
	assert stonecutting_data.get("type") == "minecraft:stonecutting", \
		"stone_slab recipe must be of type stonecutting"
	assert stonecutting_data["result"].get("count") == 2, \
		"stonecutting result_count must be 2"

	assert "dusted_item" not in ctx.data[ns].recipes, \
		"a recipe with a project ingredient must not get a vanilla recipe file"

	# Smithing transform recipe
	assert "smithed_item" in ctx.data[ns].recipes, \
		"smithed_item must have a vanilla recipe file"
	smithing_data: JsonDict = ctx.data[ns].recipes["smithed_item"].data
	assert smithing_data.get("type") == "minecraft:smithing_transform", \
		"smithed_item recipe must be of type smithing_transform"
	assert "base" in smithing_data, \
		"smithing recipe must have a base ingredient"
	assert "addition" in smithing_data, \
		"smithing recipe must have an addition ingredient"

	# Unlock_recipes advancement + function
	assert "unlock_recipes" in ctx.data[ns].advancements, \
		"unlock_recipes advancement must be generated"
	unlock_criteria: JsonDict = ctx.data[ns].advancements["unlock_recipes"].data["criteria"]
	assert all(len(criterion["conditions"]["items"]) == 1 for criterion in unlock_criteria.values()), \
		"each unlock_recipes criterion must test only the changed stack, through a single item predicate"

