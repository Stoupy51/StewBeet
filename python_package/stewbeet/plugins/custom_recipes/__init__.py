""" 🍳 Generates the custom recipes of the datapack. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import stouputils as stp
from beet import Context

from ...core.__memory__ import Mem
from ...core.definitions_helper.completion import resolve_use_remainders
from .awakened_forge import AwakenedForgeRecipeHandler
from .furnace import FurnaceRecipeHandler
from .pulverizer import PulverizerRecipeHandler
from .smithed import SmithedRecipeHandler
from .unjank import write_unjank_recipes
from .vanilla import VanillaRecipeHandler


# Main entry point
@stp.measure_time(message="Execution time of 'stewbeet.plugins.custom_recipes'")
def beet_default(ctx: Context) -> None:
	""" Main entry point for the custom recipes plugin.
	This plugin handles the generation of custom recipes for the datapack.

	Requires a valid definitions in Mem.definitions in order to function properly.

	Args:
		ctx: The beet context.
	"""
	Mem.ctx = ctx
	resolve_use_remainders()
	VanillaRecipeHandler.routine()
	SmithedRecipeHandler.routine()
	FurnaceRecipeHandler.routine()
	PulverizerRecipeHandler.routine()
	AwakenedForgeRecipeHandler.routine()
	write_unjank_recipes()

