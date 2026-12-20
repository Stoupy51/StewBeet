
# Assertions for: stewbeet.plugins.auto.lang_file

# Imports
from beet import JsonFile

from stewbeet import Context, JsonDict


# Main entry point
def beet_default(ctx: Context):
	# En_us language file must exist
	assert "minecraft:en_us" in ctx.assets.languages, \
		"minecraft:en_us language file must be generated"

	lang_data: JsonDict = ctx.assets.languages["minecraft:en_us"].data
	assert len(lang_data) > 0, \
		"en_us language file must contain at least one translation entry"

	# Every value in en_us must be a non-empty string
	for key, value in lang_data.items():
		assert isinstance(value, str) and value.strip(), \
			f"Lang entry '{key}' must be a non-empty string, got: {value!r}"

	# Loot-table text components must produce translate entries
	# "Gold Ring" from the explicit item_name -> must appear as a value somewhere
	all_values: set[str] = set(lang_data.values())
	assert any("Gold Ring" in v for v in all_values), \
		"en_us must contain 'Gold Ring' as a translated value"

	# "Copper Wire" is auto-generated from id -> must also appear
	assert any("Copper Wire" in v for v in all_values), \
		"en_us must contain 'Copper Wire' (auto-generated from id)"

	recipe = ctx.data[ctx.project_id].extra["unjank/recipe/ring.json"]
	assert isinstance(recipe, JsonFile)
	icon = recipe.data["slots"]["input"]["source"]["item"]
	lore = icon["components"]["minecraft:lore"]
	ring = ctx.data.loot_tables[f"{ctx.project_id}:i/gold_ring"].data["pools"][0]["entries"][0]
	assert lore == ring["functions"][0]["components"]["minecraft:lore"]
	assert lang_data[lore[0]["translate"]] == "A shiny ring"

	# Translate keys must follow a stable pattern
	# At least one key should be namespace-qualified (contains "tns")
	assert any("tns" in k for k in lang_data), \
		"At least one lang key must be scoped to the project namespace 'tns'"

