""" 🌐 Generates the language file of the datapack. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import stouputils as stp
from beet import Context, JsonFile, Language

from ....core.__memory__ import Mem
from ....core.utils.io import set_json_encoder
from ....core.utils.text_component import iter_data_text_files
from .utils import handle_file, lang


# Main entry point
@stp.measure_time(message="Execution time of 'stewbeet.plugins.auto.lang_file'")
def beet_default(ctx: Context) -> None:
	""" Main entry point for the lang file plugin.
	This plugin handles language file generation for the datapack.

	Args:
		ctx: The beet context.
	"""
	Mem.ctx = ctx

	for content in iter_data_text_files(ctx):
		handle_file(content)

	# Beet omits unjank recipes from ctx.data.all().
	for path, recipe in ctx.data[ctx.project_id].extra.items():
		if path.startswith("unjank/recipe/") and isinstance(recipe, JsonFile):
			handle_file(recipe)

	# Update the lang file
	lang.update(ctx.assets.languages.get("minecraft:en_us", Language()).data)
	ctx.assets.languages["minecraft:en_us"] = set_json_encoder(Language(dict(sorted(lang.items()))))

