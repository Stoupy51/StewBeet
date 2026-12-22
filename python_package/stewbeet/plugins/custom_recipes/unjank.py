
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
from pathlib import Path

from beet import JsonFile, LootTableTag, Texture
from stouputils.typing import JsonDict

from ...core import set_json_encoder
from ...core.__memory__ import Mem
from ...core.cls.items.block import Block
from ...core.cls.items.features import Mining, NoSilkTouchDrop
from ...core.cls.recipes.ingredients import Ingr
from ...core.cls.recipes.recipe import (
	AwakenedForgeRecipe,
	CraftingShapedRecipe,
	CraftingShapelessRecipe,
	PulverizingRecipe,
	RecipeBase,
)
from ...core.utils.io import write_function
from ...core.utils.versions import minecraft_version_at_least
from ...dependencies.official_libs import OFFICIAL_LIBS
from .. import source_maps
from .awakened_forge import AwakenedForgeRecipeHandler
from .furnace import NBT_FURNACE_RECIPES


# Functions
def background(name: str, width: int, height: int) -> JsonDict:
	return {
		"texture": f"stewbeet:textures/gui/unjank/{name}.png", "texture_width": width, "texture_height": height,
		"u": 0, "v": 0, "width": width, "height": height,
	}


# Constants
PULVERIZER_STATION: JsonDict = {"type": "unjank:loot", "loot": "#simplenergy:unjank/pulverizer"}
""" The distributed item supplies its name, model and source lore. """

PULVERIZER_CATEGORY: JsonDict = {
	"title": "Pulverizer",
	"menu_type": "minecraft:generic_9x3",
	# unjank takes the first resolved icon, even when SimplEnergy is absent.
	"icon": {"type": "unjank:group", "items": [PULVERIZER_STATION, {"type": "unjank:item", "item": {"id": "minecraft:furnace"}}]},
	"workstations": [PULVERIZER_STATION],
	"background": background("pulverizing", 82, 36),
	"slots": {
		"input": {"role": "input", "x": 1, "y": 9, "slot": 0},
		"result": {"role": "output", "x": 61, "y": 9},
	},
}
""" One input and one output, without a fuel slot for this electric machine. """

CRAFTER_STATION: JsonDict = {"type": "unjank:loot", "loot": ["smithed.crafter:blocks/table"]}
""" The heavy workbench item of the Smithed Crafter library. """

CRAFTER_CATEGORY: JsonDict = {
	"title": {"translate": "block.smithed.crafter"},
	"menu_type": "minecraft:generic_9x3",
	"icon": CRAFTER_STATION,
	"workstations": [CRAFTER_STATION],
	"background": {
		"texture": "minecraft:textures/gui/container/crafting_table.png", "texture_width": 256, "texture_height": 256,
		"u": 29, "v": 16, "width": 116, "height": 54,
	},
	"slots": {
		**{
			f"grid_{row}_{col}": {"role": "input", "x": 1 + 18 * col, "y": 1 + 18 * row, "slot": 9 * row + 2 + col}
			for row in range(3) for col in range(3)
		},
		"result": {"role": "output", "x": 95, "y": 19},
	},
}
""" Written until the library declares it itself: https://github.com/Smithed-MC/Libraries/pull/74 """

COOKING_STATIONS: dict[str, str] = {"smelting": "furnace", "blasting": "blast_furnace", "smoking": "smoker"}

# Functions
def recipe_hint(label: str, value: str = "") -> JsonDict:
	line: JsonDict = {"text": label, "color": "gray", "italic": False}
	if value:
		line["extra"] = [{"text": ": ", "color": "aqua", "extra": [value]}]
	return line


def forge_station(lore: list[JsonDict]) -> JsonDict:
	return {"type": "unjank:item", "item": {"id": "minecraft:recovery_compass", "components": {
		"minecraft:item_model": "stardust:awakened_stardust", "minecraft:item_name": "Awakened Forge", "minecraft:lore": lore,
	}}}


def write_unjank_recipes() -> None:
	""" Export custom recipes with their final items for JEI through unjank. """
	pulverizer: dict[str, JsonDict] = {}
	smithed: dict[str, JsonDict] = {}
	forge: dict[str, JsonDict] = {}
	cooking: dict[str, dict[str, JsonDict]] = {kind: {} for kind in NBT_FURNACE_RECIPES}
	for item, definition in source_maps.attributed(Mem.definitions.items()):
		for index, recipe in enumerate(definition.recipes):
			name: str = f"{item}_{index}"
			match recipe["type"]:
				case PulverizingRecipe.type:
					pulverizer[name] = pulverizing_slots(item, recipe)
				case CraftingShapedRecipe.type:
					smithed[name] = shaped_slots(item, CraftingShapedRecipe.from_dict(recipe))
				case CraftingShapelessRecipe.type:
					smithed[name] = shapeless_slots(item, CraftingShapelessRecipe.from_dict(recipe))
				case AwakenedForgeRecipe.type:
					forge[name] = forge_slots(item, AwakenedForgeRecipe.from_dict(recipe))
				case kind if kind in NBT_FURNACE_RECIPES:
					cooked = NBT_FURNACE_RECIPES[kind].from_dict(recipe)
					cooking[kind][name] = {"input": {"source": item_source(cooked.ingredient)}, "result": result_slot(item, cooked)}
				case _:
					continue

	write_harvests()
	if forge:
		station = forge_station([])
		write_category(owner="stardust", name="awakened_forge", recipes=forge, category={
			"title": "Awakened Forge", "icon": station, "workstations": [station],
			"background": background("awakened_forge", 134, 54),
			"slots": {
				**{f"input_{i}": {"role": "input", "x": 1 + 18 * (i % 4), "y": 1 + 18 * (i // 4)} for i in range(12)},
				"forge": {"role": "crafting_station", "x": 83, "y": 2},
				"result": {"role": "output", "x": 113, "y": 19},
			},
		})
	if pulverizer:
		Mem.ctx.data.loot_tables_tags["simplenergy:unjank/pulverizer"] = LootTableTag({
			"values": [{"id": "simplenergy:i/pulverizer", "required": False}],
		})
		write_category(owner="simplenergy", name="pulverizer", category=PULVERIZER_CATEGORY, recipes=pulverizer)
	# Without the library vanilla recipes do the crafting, and a category no pack declares stops the server
	if smithed and OFFICIAL_LIBS["smithed.crafter"]["is_used"]:
		write_category(owner="smithed.crafter", name="crafter", category=CRAFTER_CATEGORY, recipes=smithed)
		write_function(
			f"{Mem.ctx.project_id}:calls/smithed_crafter/unjank",
			'execute if block ~ ~ ~ barrel if data storage smithed.custom_block:main {blockApi:{id:"smithed:crafter"}} '
			'run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id set value "smithed.crafter:crafter"',
			tags=["smithed.crafter:block/place"],
		)
	for kind, recipes in cooking.items():
		# Furnace NBT Recipes declares its categories from 1.14.0, which needs Minecraft 26.4
		if recipes and not minecraft_version_at_least((26, 4)):
			write_cooking_category(kind, recipes)
		else:
			write_recipes("furnace_nbt_recipes", kind, recipes)


def write_cooking_category(kind: str, recipes: dict[str, JsonDict]) -> None:
	""" The category of a furnace kind, and the placed blocks that open it. """
	block: str = COOKING_STATIONS[kind]
	menu: str = f"minecraft:{block}"
	station: JsonDict = {"type": "unjank:item", "item": {"id": menu}}
	write_category(owner="furnace_nbt_recipes", name=kind, recipes=recipes, category={
		"menu_type": menu,
		"title": {"translate": f"gui.jei.category.{kind}"}, "icon": station, "workstations": [station],
		"background": {
			"texture": f"minecraft:textures/gui/container/{block}.png", "texture_width": 256, "texture_height": 256,
			"u": 55, "v": 16, "width": 82, "height": 54,
		},
		"slots": {"input": {"role": "input", "x": 1, "y": 1, "slot": 0}, "result": {"role": "output", "x": 61, "y": 19}},
	})
	write_function(
		f"{Mem.ctx.project_id}:calls/furnace_nbt_recipes/unjank",
		f'execute if block ~ ~ ~ {menu} unless data block ~ ~ ~ components."minecraft:custom_data".unjank.container_id '
		'run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id '
		f'set value "furnace_nbt_recipes:{kind}"',
		tags=["furnace_nbt_recipes:v1/configure_furnace"],
	)


def write_category(owner: str, name: str, category: JsonDict, recipes: dict[str, JsonDict]) -> None:
	Mem.ctx.data[owner].extra[f"unjank/recipe_category/{name}.json"] = set_json_encoder(JsonFile(category))
	texture: str = category["background"]["texture"]
	if texture.startswith("stewbeet:"):
		source: Path = Path(__file__).parent / "assets" / Path(texture).name
		Mem.ctx.assets.textures[texture.replace(":textures/", ":").removesuffix(".png")] = Texture(source_path=source)
	write_recipes(owner, name, recipes)


def write_recipes(owner: str, name: str, recipes: dict[str, JsonDict]) -> None:
	ns: str = Mem.ctx.project_id
	for recipe_name, slots in recipes.items():
		Mem.ctx.data[ns].extra[f"unjank/recipe/{name}/{recipe_name}.json"] = set_json_encoder(
			JsonFile({"category": f"{owner}:{name}", "slots": slots})
		)


def forge_slots(item: str, recipe: AwakenedForgeRecipe) -> JsonDict:
	stacks = [
		(ingredient, count)
		for ingredient in recipe.ingredients for count in AwakenedForgeRecipeHandler.stack_counts(ingredient)
	]
	slots: JsonDict = {f"input_{i}": {"source": item_source(ingr), "count": count} for i, (ingr, count) in enumerate(stacks)}
	# Unjank 0.2.4 sends counts but its JEI plugin displays every stack as one.
	lore = [recipe_hint("Drop on the central glass"), *(recipe_hint(ingr.to_name(), str(count)) for ingr, count in stacks)]
	slots["forge"] = {"source": forge_station(lore)}
	slots["result"] = result_slot(item, recipe)
	return slots


def write_harvests() -> None:
	mining: dict[str, JsonDict] = {}
	seeds: dict[str, JsonDict] = {}
	blocks = ((item, block) for item, block in Mem.definitions.items() if isinstance(block, Block))
	for item, block in source_maps.attributed(blocks):
		drop = block.no_silk_touch_drop
		if isinstance(drop, str):
			drop = NoSilkTouchDrop(id=drop)
		if isinstance(drop, NoSilkTouchDrop) and drop.id:
			tool = (block.mining or Mining(level="diamond")).tools[0]
			mining[item] = harvest_slots(item, tool, recipe_hint("Without Silk Touch"), drop.id, drop.count)

		seed = block.growing_seed
		if not seed or isinstance(seed.loots, str):
			continue
		minutes, seconds = divmod(seed.seconds, 60)
		grow_time = recipe_hint("Grow time", f"{minutes}m {seconds}s")
		soil = f"minecraft:{seed.planted_on}"
		for i, loot in enumerate(seed.loots):
			# A namespaced non-vanilla pool points to another loot table, not a single item.
			if loot.id.rpartition(":")[0] not in ("", "minecraft"):
				continue
			seeds[f"{item}_{i}"] = harvest_slots(item, soil, grow_time, loot.id, loot.rolls)

	write_harvest_category("mining", "minecraft:diamond_pickaxe", mining)
	write_harvest_category("growing_seeds", "minecraft:wheat_seeds", seeds)


def write_harvest_category(name: str, icon: str, recipes: dict[str, JsonDict]) -> None:
	if not recipes:
		return
	write_category(owner="stewbeet", name=name, recipes=recipes, category={
		"title": name.replace("_", " ").title(), "icon": {"type": "unjank:item", "item": {"id": icon}}, "workstations": [],
		"background": background("harvesting", 82, 36),
		"slots": {
			"input": {"role": "input", "x": 1, "y": 19 if name == "mining" else 1},
			"context": {"role": "crafting_station", "x": 1, "y": 1 if name == "mining" else 19},
			"result": {"role": "output", "x": 61, "y": 10},
		},
	})


def harvest_slots(item: str, context: str, detail: JsonDict, result: str, count: int | JsonDict) -> JsonDict:
	match count:
		case int(size):
			amount = str(size)
		case {"min": int(low), "max": int(high)}:
			size, amount = low, f"{low}-{high}"
		case _:
			size, amount = 1, "Variable"
	lore = [detail, recipe_hint("Base drops", amount)]
	return {
		"input": {"source": item_source(Ingr(item))},
		"context": {"source": {"type": "unjank:item", "item": {"id": context, "components": {"minecraft:lore": lore}}}},
		# A seed can roll zero, but unjank only accepts positive slot counts.
		"result": {"source": item_source(Ingr(result)), "count": max(1, size)},
	}


def pulverizing_slots(item: str, recipe: RecipeBase) -> JsonDict:
	""" The slots of a pulverizer recipe, its ingredient defaulting to the item itself as in the SimplEnergy calls. """
	pulverizing: PulverizingRecipe = PulverizingRecipe.from_dict(
		recipe if recipe.get("ingredient") else {**recipe, "ingredient": Ingr(item)}
	)
	return {"input": {"source": item_source(pulverizing.ingredient)}, "result": result_slot(item, pulverizing)}


def shaped_slots(item: str, recipe: CraftingShapedRecipe) -> JsonDict:
	""" The slots of a shaped recipe, placed at the top left of the 3x3 grid. """
	slots: JsonDict = {
		f"grid_{row}_{col}": {"source": item_source(recipe.ingredients[char])}
		for row, line in enumerate(recipe.shape)
		for col, char in enumerate(line)
		if char in recipe.ingredients
	}
	slots["result"] = result_slot(item, recipe)
	return slots


def shapeless_slots(item: str, recipe: CraftingShapelessRecipe) -> JsonDict:
	""" The slots of a shapeless recipe, filled in order from the top left of the 3x3 grid. """
	slots: JsonDict = {f"grid_{i // 3}_{i % 3}": {"source": item_source(ingr)} for i, ingr in enumerate(recipe.ingredients)}
	slots["result"] = result_slot(item, recipe)
	return slots


def item_source(ingredient: Ingr) -> JsonDict:
	item_id = ingredient.to_id()
	external = Mem.external_definitions.get(item_id)
	if item_id.startswith(f"{Mem.ctx.project_id}:") or (external is not None and external.loot_table is not None):
		return {"type": "unjank:loot", "loot": [ingredient.register_loot_table(1)]}
	return {"type": "unjank:item", "item": ingredient.to_item()}


def result_slot(item: str, recipe: RecipeBase) -> JsonDict:
	# unjank counts are integers, so a random result count shows its minimum.
	count: int | JsonDict = recipe.get("result_count", 1)
	return {"source": item_source(recipe.result or Ingr(item)), "count": count["min"] if isinstance(count, dict) else count}

