
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import contextlib
import importlib
import io
import os
import shutil
import sys

import stouputils as stp
from beet import ProjectConfig

from .utils import get_project_config

# Constants
KEPT_CACHES: tuple[str, ...] = ("stewbeet", "vanilla")
""" Beet caches a clean keeps: the downloaded libraries, vanilla renders and client jar, and what is derived from them. """


def force_utf8_output() -> None:
	""" Make stdout and stderr encode UTF-8 whatever the console's code page is.

	Windows consoles default to a legacy code page (cp1252 in Western locales)which cannot encode the emoji in the template list or the
	box-drawing characters in `--help`. Printing either raised UnicodeEncodeError and took the command down before it did anything,
	so `stewbeet init` failed on a first run. `errors="replace"` keeps a terminal that genuinely cannot render a glyph
	from crashing on it.
	"""
	for stream in (sys.stdout, sys.stderr):
		# Only a real text stream can be reconfigured: a captured or redirected one is left alone
		if isinstance(stream, io.TextIOWrapper):
			stream.reconfigure(encoding="utf-8", errors="replace")


@stp.handle_error(message="Error while running 'stewbeet'", error_log=stp.LogLevels.WARNING_TRACEBACK, callback=lambda _: sys.exit(1))
def main() -> None:
	force_utf8_output()
	second_arg: str = sys.argv[1].lower() if len(sys.argv) >= 2 else ""
	if second_arg == "" and len(sys.argv) == 1:
		sys.argv.append("build")

	if second_arg in ("--help", "-h", "help"):
		return print_help()

	# Print the version of stewbeet, beet, bolt, mecha, and stouputils
	if second_arg in ("--version", "-v", "version"):
		max_depth: int = int(sys.argv[-1]) if len(sys.argv) == 3 else 2
		return stp.show_version("stewbeet", primary_color=stp.RED, secondary_color=stp.GREEN, max_depth=max_depth)

	# Handle "init/template" command (local imports: every one of these commands drags dependencies
	# the far more frequent "build" has no use for, `migrate` alone costs a fifth of a second of requests)
	if second_arg in ("init", "template"):
		from .core.template import template_command
		return template_command()

	# Handle "migrate" command
	if second_arg == "migrate":
		from .core.migrate import migrate_command
		return migrate_command()

	# Handle "dump" command
	if second_arg == "dump":
		from .core.dump import dump_command
		return dump_command()

	# Try to find and load the beet configuration file
	cfg: ProjectConfig = get_project_config()

	if second_arg in ["clean", "rebuild"]:
		clean_project(cfg)
		# Replace "rebuild" by "build" to continue the process
		if second_arg == "rebuild":
			sys.argv[1] = "build"

	if second_arg != "clean":
		run_beet(cfg)
	sys.exit(0)


def print_help() -> None:
	""" Print the commands of stewbeet and of beet, with their options. """
	from importlib.metadata import version
	separator: str = "─" * 60
	print(f"""
{stp.CYAN}{separator}{stp.RESET}
{stp.CYAN}StewBeet {stp.GREEN}CLI {stp.CYAN}v{version('stewbeet')}{stp.RESET}
{stp.CYAN}{separator}{stp.RESET}
{stp.CYAN}Usage:{stp.RESET} stewbeet <command> [options]

{stp.CYAN}StewBeet commands:{stp.RESET}
  {stp.GREEN}--version, -v{stp.RESET} [depth]         Show version information for stewbeet and dependencies
  {stp.GREEN}--help, -h{stp.RESET}                    Show this help message
  {stp.GREEN}init, template{stp.RESET}                Initialize a new StewBeet project from template
  {stp.GREEN}migrate{stp.RESET} [template] [--python] [--dry-run]  Turn an existing datapack/resource pack into a StewBeet project
  {stp.GREEN}dump{stp.RESET}                          Create a zip archive of the project (excludes build artifacts)
  {stp.GREEN}clean{stp.RESET}                         Clean caches and output directories, keeping downloads
  {stp.GREEN}rebuild{stp.RESET}                       Clean and rebuild the project

{stp.CYAN}Beet commands:{stp.RESET}
  {stp.GREEN}build{stp.RESET}                         Build the current project
  {stp.GREEN}watch{stp.RESET}                         Watch the project directory and build on file changes
  {stp.GREEN}link{stp.RESET}                          Link the generated resource pack and datapack to Minecraft
  {stp.GREEN}cache{stp.RESET}                         Inspect or clear the cache
  {stp.GREEN}ast{stp.RESET}                           Inspect cached mecha ast
  {stp.GREEN}codegen{stp.RESET}                       Inspect cached bolt codegen
  {stp.GREEN}memo{stp.RESET}                          Inspect and manage bolt memo storage

{stp.CYAN}Beet options:{stp.RESET}
  {stp.GREEN}-p, --project PATH{stp.RESET}            Select project
  {stp.GREEN}-s, --set OPTION{stp.RESET}              Set config option
  {stp.GREEN}-l, --log LEVEL{stp.RESET}               Configure output verbosity
{stp.CYAN}{separator}{stp.RESET}
""".strip())


def clean_project(cfg: ProjectConfig) -> None:
	""" Remove the beet cache but its downloads, the build output, every __pycache__, the item renders and the debug definitions. """
	stp.info("Cleaning project and caches...")

	# Downloads only change with a release, and fetching them again is most of a rebuild's time on a slow network
	with contextlib.suppress(Exception):
		from beet.toolchain.project import Project
		project = Project(resolved_config=cfg)
		project.clear_cache(["*", *(f"!{name}" for name in KEPT_CACHES)])

	# Remove the output directory specified in the config
	shutil.rmtree(str(cfg.output), ignore_errors=True)

	# Remove all __pycache__ folders
	for root, dirs, _ in os.walk("."):
		if "__pycache__" in dirs:
			cache_dir: str = os.path.join(root, "__pycache__")
			shutil.rmtree(cache_dir, ignore_errors=True)

	# Remove the item renders folder (the rest of what the manual caches lives in .beet_cache)
	stewbeet_meta = cfg.meta.get("stewbeet", {})
	renders_path: str = stewbeet_meta.get("iso_renders_path", "")
	if not renders_path:
		legacy: str = stewbeet_meta.get("manual", {}).get("cache_path", "")
		renders_path = f"{legacy}/items" if legacy else ""
	if renders_path and os.path.exists(renders_path):
		shutil.rmtree(renders_path, ignore_errors=True)

	# Remove debug definitions file if it exists
	definitions_debug: str = cfg.meta.get("stewbeet", {}).get("definitions_debug", "")
	if definitions_debug and os.path.exists(definitions_debug):
		os.remove(definitions_debug)
	stp.info("Cleaning done!")


def run_beet(cfg: ProjectConfig) -> None:
	""" Import the pipeline up front for readable errors, then hand the command line to beet. """
	# Add current directory to Python path
	current_dir: str = os.getcwd()
	if current_dir not in sys.path:
		sys.path.insert(0, current_dir)

	# Stop callback when an error occurs during plugin import
	def stop_callback(exception: BaseException) -> None:
		sys.exit(1)

	# Try to import all pipeline (upfront, only for nice error messages)
	modules_before: set[str] = set(sys.modules)
	for plugin in cfg.pipeline:
		stp.handle_error(importlib.import_module, error_log=stp.LogLevels.WARNING_TRACEBACK, callback=stop_callback)(plugin)

	# Forget project-local modules so beet re-imports them in its own tracked region,
	# else `stewbeet watch` ignores edits to project source files.
	for name in set(sys.modules) - modules_before:
		module = sys.modules.get(name)
		filename: str | None = getattr(module, "__file__", None)
		if filename and "site-packages" not in filename and filename.startswith(current_dir):
			del sys.modules[name]

	# Run beet with all remaining arguments
	from beet.toolchain.cli import main as beet_main
	beet_main()


if __name__ == "__main__":
	main()

