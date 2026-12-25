""" Unpacks the libraries of a project, for the language server of its editor to know the names they define. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import json
import os
import shutil
from pathlib import Path
from typing import IO
from zipfile import ZipFile

import stouputils as stp
from beet import Context
from stouputils.typing import JsonDict

from ....core.utils.libs import lib_archives
from ....dependencies.download_manager import DownloadedLib, get_lib_paths, mc_str, resolve_modrinth_lib

# Constants
CACHE_NAME: str = "stewbeet_libs"
""" Beet cache slot holding one folder per library, which the `dependencies` of a glare.toml name. """
CONFIG: str = f"""\
# Written by StewBeet for the Glare extension of this computer, and left out of git. Empty this file to opt out.
dependencies = [".beet_cache/{CACHE_NAME}"]
"""
EXTENSION: str = ".*/extensions/glare.glare-*"
""" Where VS Code and the editors made from it install Glare, from the home folder. """
FORMAT_KEYS: tuple[str, ...] = ("pack_format", "supported_formats", "min_format", "max_format")
MODRINTH_PAGE: str = "https://modrinth.com/datapack/"


# Functions
def unpack_libraries(ctx: Context) -> None:
	""" Unpack the datapacks a project uses in the beet cache, when its glare.toml names the folder they go in.

	That file is created when Glare is installed in the editor and the project has none.
	Glare takes no archive as a dependency, and leaves out one made for another version of the game.
	Only what changed since the last build is unpacked.
	"""
	config: Path = ctx.directory / "glare.toml"
	used: bool = CACHE_NAME in config.read_text(encoding="utf-8") if config.exists() else any(Path.home().glob(EXTENSION))
	if not used:
		return

	formats: JsonDict = {key: value for key, value in ctx.data.mcmeta.data["pack"].items() if key in FORMAT_KEYS}
	archives: dict[str, str] = {Path(path).stem: path for path in lib_archives(ctx, "datapack")}
	archives |= {lib.name: lib.datapack_path for lib in [*get_lib_paths(ctx), *required_packs(ctx)] if lib.datapack_path}
	# As text, since the tuples of the formats come back from the cache as lists
	wanted: dict[str, str] = {name: json.dumps([path, os.path.getmtime(path), formats]) for name, path in archives.items()}

	cache = ctx.cache[CACHE_NAME]
	unpacked: dict[str, str] = cache.json.setdefault("unpacked", {})
	for name in [name for name, source in unpacked.items() if source != wanted.get(name)]:
		shutil.rmtree(cache.directory / name, ignore_errors=True)
		del unpacked[name]

	missing: list[str] = [name for name in wanted if name not in unpacked]
	if missing:
		stp.multithreading(unpack_library, [(archives[name], cache.directory / name, formats) for name in missing], use_starmap=True)
		unpacked.update({name: wanted[name] for name in missing})

	# Last, since Glare refuses a glare.toml naming a folder that is not there
	if not config.exists():
		cache.directory.mkdir(parents=True, exist_ok=True)
		create_config(config)


def required_packs(ctx: Context) -> list[DownloadedLib]:
	""" The packs a player installs beside this one, which a build does not embed, downloaded from the Modrinth page they name. """
	required: JsonDict = ctx.meta.get("stewbeet", {}).get("load_dependencies", {})
	packs: list[DownloadedLib | None] = [
		resolve_modrinth_lib(ctx, name, lib | {"modrinth_slug": lib["url"].removeprefix(MODRINTH_PAGE)}, mc_str(ctx))
		for name, lib in required.items() if "source" not in lib and lib["url"].startswith(MODRINTH_PAGE)
	]
	return [pack for pack in packs if pack]


def unpack_library(archive: str | IO[bytes], folder: Path, formats: JsonDict) -> None:
	""" Unpack a datapack, the formats of its pack.mcmeta replaced by the ones given.

	>>> from io import BytesIO
	>>> from tempfile import TemporaryDirectory
	>>> with ZipFile(library := BytesIO(), "w") as pack:
	...     pack.writestr("pack.mcmeta", '{"pack": {"description": "Fluid", "pack_format": 81}}')
	>>> with TemporaryDirectory() as folder:
	...     unpack_library(library, Path(folder), {"min_format": [129, 0], "max_format": [9999, 0]})
	...     print((Path(folder) / "pack.mcmeta").read_text(encoding="utf-8"))
	{"pack": {"description": "Fluid", "min_format": [129, 0], "max_format": [9999, 0]}}
	"""
	with ZipFile(archive) as pack:
		pack.extractall(folder)
	manifest: Path = folder / "pack.mcmeta"
	content: JsonDict = json.loads(manifest.read_text(encoding="utf-8"))
	content["pack"] = {key: value for key, value in content["pack"].items() if key not in FORMAT_KEYS} | formats
	manifest.write_text(json.dumps(content), encoding="utf-8")


def create_config(config: Path) -> None:
	""" Write the glare.toml, and leave it out of git on this computer only, since the others of the project may not use Glare.

	>>> from tempfile import TemporaryDirectory
	>>> with TemporaryDirectory() as folder:
	...     (Path(folder) / ".git/info").mkdir(parents=True)
	...     (Path(folder) / "pack").mkdir()
	...     create_config(Path(folder) / "pack/glare.toml")
	...     print((Path(folder) / ".git/info/exclude").read_text(encoding="utf-8"), end="")
	/pack/glare.toml
	"""
	config.write_text(CONFIG, encoding="utf-8")
	repository: Path | None = next((folder for folder in config.parents if (folder / ".git/info").is_dir()), None)
	if repository:
		with (repository / ".git/info/exclude").open("a", encoding="utf-8") as exclude:
			exclude.write(f"/{config.relative_to(repository).as_posix()}\n")

