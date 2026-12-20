
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
from pathlib import Path

from beet import JsonFile, LootTableTag, TextFile, Texture
from stouputils.typing import JsonDict

from ...core import set_json_encoder
from ...core.__memory__ import Mem
from ...core.cls.items.item import Item
from ...core.cls.recipes.ingredients import Ingr
from ...core.cls.recipes.recipe import CraftingShapedRecipe, CraftingShapelessRecipe, PulverizingRecipe, RecipeBase
from ...core.utils.io import write_function
from .. import source_maps
from .furnace import NBT_FURNACE_RECIPES

# Constants
PULVERIZER_STATION: JsonDict = {"type": "unjank:loot", "loot": "#simplenergy:unjank/pulverizer"}
""" The distributed item supplies its name, model and source lore. """

SMITHED_CRAFTER_STATION: JsonDict = {
	"type": "unjank:item",
	"item": {"id": "minecraft:furnace", "components": {
		"minecraft:item_model": "smithed.crafter:table",
		"minecraft:item_name": "Heavy workbench",
	}},
}
""" The heavy workbench of the Smithed Crafter library, a furnace with its own model. """

PULVERIZER_CATEGORY: JsonDict = {
	"title": "Pulverizer",
	"menu_type": "minecraft:generic_9x3",
	# unjank takes the first resolved icon, even when SimplEnergy is absent.
	"icon": {"type": "unjank:group", "items": [PULVERIZER_STATION, {"type": "unjank:item", "item": {"id": "minecraft:furnace"}}]},
	"workstations": [PULVERIZER_STATION],
	"background": {
		"texture": "stewbeet:textures/gui/unjank/pulverizing.png",
		"texture_width": 82,
		"texture_height": 36,
		"u": 0,
		"v": 0,
		"width": 82,
		"height": 36,
	},
	"slots": {
		"input": {"role": "input", "x": 1, "y": 9, "slot": 0},
		"result": {"role": "output", "x": 61, "y": 9},
	},
}
""" One input and one output, without a fuel slot for this electric machine. """

SMITHED_CRAFTER_CATEGORY: JsonDict = {
	"title": "Smithed Crafter",
	"menu_type": "minecraft:generic_9x3",
	"icon": SMITHED_CRAFTER_STATION,
	"workstations": [SMITHED_CRAFTER_STATION],
	"background": {
		"texture": "stewbeet:textures/gui/unjank/crafting.png",
		"texture_width": 116,
		"texture_height": 54,
		"u": 0,
		"v": 0,
		"width": 116,
		"height": 54,
	},
	"slots": {
		**{
			f"grid_{row}_{col}": {"role": "input", "x": 1 + 18 * col, "y": 1 + 18 * row, "slot": 9 * row + 2 + col}
			for row in range(3) for col in range(3)
		},
		"result": {"role": "output", "x": 95, "y": 19},
	},
}
""" JEI's 116 by 54 crafting layout. """

COOKING_STATIONS: dict[str, str] = {"smelting": "furnace", "blasting": "blast_furnace", "smoking": "smoker"}


# Functions
def write_unjank_recipes() -> None:
	""" Export custom recipes with their final items for JEI through unjank. """
	pulverizer: dict[str, JsonDict] = {}
	smithed: dict[str, JsonDict] = {}
	cooking: dict[str, dict[str, JsonDict]] = {kind: {} for kind in NBT_FURNACE_RECIPES}
	for item, _ in source_maps.attributed(Mem.definitions.items()):
		for index, recipe in enumerate(Item.from_id(item).recipes):
			name: str = f"{item}_{index}"
			if recipe["type"] == PulverizingRecipe.type:
				pulverizer[name] = pulverizing_slots(item, recipe)
			elif recipe["type"] == CraftingShapedRecipe.type:
				smithed[name] = shaped_slots(item, CraftingShapedRecipe.from_dict(recipe))
			elif recipe["type"] == CraftingShapelessRecipe.type:
				smithed[name] = shapeless_slots(item, CraftingShapelessRecipe.from_dict(recipe))
			elif recipe["type"] in NBT_FURNACE_RECIPES:
				cooked = NBT_FURNACE_RECIPES[recipe["type"]].from_dict(recipe)
				cooking[recipe["type"]][name] = {
					"input": {"source": item_source(cooked.ingredient)}, "result": result_slot(item, cooked),
				}

	if pulverizer:
		Mem.ctx.data.loot_tables_tags["simplenergy:unjank/pulverizer"] = LootTableTag({
			"values": [{"id": "simplenergy:i/pulverizer", "required": False}],
		})
		write_category(owner="simplenergy", name="pulverizer", category=PULVERIZER_CATEGORY, recipes=pulverizer)
	if smithed:
		write_category(owner="smithed.crafter", name="crafter", category=SMITHED_CRAFTER_CATEGORY, recipes=smithed)
		write_function(
			f"{Mem.ctx.project_id}:calls/smithed_crafter/unjank",
			'execute if block ~ ~ ~ barrel if data storage smithed.custom_block:main {blockApi:{id:"smithed:crafter"}} '
			'run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id set value "smithed.crafter:crafter"',
			tags=["smithed.crafter:block/place"],
		)
	for kind, recipes in cooking.items():
		if not recipes:
			continue
		menu = f"minecraft:{COOKING_STATIONS[kind]}"
		station: JsonDict = {"type": "unjank:item", "item": {"id": menu}}
		write_category(owner="furnace_nbt_recipes", name=kind, recipes=recipes, category={
			"menu_type": menu,
			"title": {"translate": f"gui.jei.category.{kind}"}, "icon": station, "workstations": [station],
			"background": {
				"texture": "stewbeet:textures/gui/unjank/cooking.png", "texture_width": 82, "texture_height": 54,
				"u": 0, "v": 0, "width": 82, "height": 54,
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
	""" Write the recipes of a category in the project namespace, and the category in its owner namespace. """
	ns: str = Mem.ctx.project_id
	Mem.ctx.data[owner].extra[f"unjank/recipe_category/{name}.json"] = set_json_encoder(JsonFile(category))
	assets: Path = Path(__file__).parent / "assets"
	texture: str = category["background"]["texture"].removeprefix("stewbeet:textures/").removesuffix(".png")
	Mem.ctx.assets.textures[f"stewbeet:{texture}"] = Texture(source_path=assets / f"{Path(texture).name}.png")
	Mem.ctx.assets.extra["JEI-LICENSE.txt"] = TextFile(source_path=assets / "JEI-LICENSE.txt")

	for recipe_name, slots in recipes.items():
		Mem.ctx.data[ns].extra[f"unjank/recipe/{name}/{recipe_name}.json"] = set_json_encoder(
			JsonFile({"category": f"{owner}:{name}", "slots": slots})
		)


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

