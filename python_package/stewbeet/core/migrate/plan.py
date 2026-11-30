""" Everything `stewbeet migrate` will do, worked out before anything on disk changes.

A dry run prints the plan, a real run prints it and then applies it, so `--dry-run` shows exactly what happens.
"""
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import json
import re
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

import stouputils as stp
from beet import run_beet

from .packs import FoundPack
from .to_python import PythonSources, classify, contrib_plugins, convert_datapack

# Constants
TEMPLATE_ICONS: tuple[str, ...] = ("src/pack.png", "assets/pack.png")
""" Where a template may keep its pack.png. The migrated icon goes wherever the chosen template has it. """

DISCARDED_SHOWN: int = 10
""" Files of each namespace the plan lists among those a conversion does not keep, before it only counts the others. """

RESOURCE_PACK_CONFIG: str = """
# Loads src/assets/, where `stewbeet migrate` moved your resource pack
resource_pack:
    name: "resource_pack"
    load: ["src"]
"""
""" Appended to a template's beet.yml that only builds a datapack, when a resource pack is migrated. """

BOLT_REQUIRE: re.Pattern[str] = re.compile(r"^[ ]*-[ ]*[\"']?bolt[\"']?[ ]*\r?\n", re.MULTILINE)
""" The line of a beet.yml `require` list that loads bolt. """


# Classes
@dataclass(frozen=True)
class Move:
	source: Path
	destination: Path

@dataclass(frozen=True)
class Extract:
	""" A template file written as it is in the template. """
	member: str

@dataclass(frozen=True)
class Skip:
	""" A template file left out. """
	member: str
	reason: str

@dataclass(frozen=True)
class Delete:
	path: Path
	reason: str

@dataclass(frozen=True)
class RemoveFolder:
	""" A pack folder that the moves leave empty. """
	path: Path

@dataclass(frozen=True)
class WriteConfig:
	""" The template's beet.yml, filled in from the migrated packs. """
	text: str
	changes: tuple[str, ...]

@dataclass(frozen=True)
class ConvertToPython:
	""" A datapack's data/ written as Python source in src/, and removed once it is. Binary files are copied to src/data/. """
	data: Path
	sources: PythonSources

Step = Move | Extract | Skip | Delete | RemoveFolder | WriteConfig | ConvertToPython


@dataclass(frozen=True)
class MigrationPlan:
	working_dir: Path
	steps: tuple[Step, ...]
	""" In the order they are applied. """
	warnings: tuple[str, ...]

	def describe(self) -> list[str]:
		""" One line per step, the way the terminal shows the plan. """
		return [line for step in self.steps for line in self.describe_step(step)]

	def conflicts(self) -> list[str]:
		""" Why the plan cannot run, empty when it can. Nothing is written unless this is empty. """
		moves: list[Move] = [step for step in self.steps if isinstance(step, Move)]
		written: list[Path] = [self.working_dir / step.member for step in self.steps if isinstance(step, Extract)]
		taken: list[str] = [f"{self.relative(move.destination)} already exists" for move in moves if move.destination.exists()]
		clashing: list[str] = [
			f"the template writes {self.relative(path)}, where {self.relative(move.source)} is moving"
			for move in moves for path in written if path.is_relative_to(move.destination)
		]
		return taken + clashing + self.python_conflicts()

	def python_conflicts(self) -> list[str]:
		""" Why the Python cannot be written: pack not convertible, a file already there, or source that does not compile. """
		conflicts: list[str] = []
		for step in self.steps:
			if not isinstance(step, ConvertToPython):
				continue
			conflicts += step.sources.conflicts
			if step.data.is_relative_to(self.working_dir / "src"):
				conflicts.append(f"{self.relative(step.data)} is inside src/, where the Python is written")
			for path, text in step.sources.files.items():
				if (self.working_dir / "src" / path).exists():
					conflicts.append(f"src/{path} already exists")
				try:
					compile(text, path, "exec")
				except SyntaxError as error:
					conflicts.append(f"the Python generated for src/{path} does not compile: {error}")
		return conflicts

	def apply(self, template: zipfile.ZipFile) -> None:
		for step in self.steps:
			match step:
				case Move(source, destination):
					destination.parent.mkdir(parents=True, exist_ok=True)
					shutil.move(source, destination)
				case Extract(member):
					template.extract(member, self.working_dir)
				case WriteConfig(text):
					(self.working_dir / "beet.yml").write_text(text, encoding="utf-8", newline="")
				case Delete(path):
					path.unlink()
				case RemoveFolder(path):
					path.rmdir()
				case ConvertToPython(data, sources):
					src: Path = self.working_dir / "src"
					for path, text in sources.files.items():
						(src / path).parent.mkdir(parents=True, exist_ok=True)
						(src / path).write_text(text, encoding="utf-8", newline="\n")
					for original, destination in sources.binaries:
						(src / destination).parent.mkdir(parents=True, exist_ok=True)
						shutil.copy2(original, src / destination)
					shutil.rmtree(data)
				case Skip():
					pass

	def describe_step(self, step: Step) -> list[str]:
		match step:
			case Move(source, destination):
				return [f"move    {self.relative(source)} -> {self.relative(destination)}"]
			case Extract(member):
				return [f"add     {member}"]
			case Skip(member, reason):
				return [f"skip    {member} ({reason})"]
			case WriteConfig(_, changes):
				return ["write   beet.yml", *(f"          {change}" for change in changes)]
			case Delete(path, reason):
				return [f"delete  {self.relative(path)} ({reason})"]
			case RemoveFolder(path):
				return [f"remove  {self.relative(path)}/ (empty once moved)"]
			case ConvertToPython(data, sources):
				counts: list[str] = [f"{count} {name}" for name, count in sorted(sources.counts.items())]
				return [
					f"convert {self.relative(data)} -> Python in src/ ({len(sources.files)} files), then remove it",
					f"          {', '.join(counts)}",
					*describe_discarded(sources.discarded),
				]

	def relative(self, path: Path) -> str:
		return path.relative_to(self.working_dir).as_posix()


# Functions
def describe_discarded(paths: tuple[str, ...]) -> list[str]:
	""" The files StewBeet writes again and so does not keep, `DISCARDED_SHOWN` of each namespace.

	>>> describe_discarded(("c/tags/item/a.json", "c/tags/item/b.json"))
	['          dropped, StewBeet writes them again:', '            c/tags/item/a.json', '            c/tags/item/b.json']
	"""
	if not paths:
		return []

	lines: list[str] = ["          dropped, StewBeet writes them again:"]
	by_namespace: dict[str, list[str]] = {}
	for path in paths:
		by_namespace.setdefault(path.split("/")[0], []).append(path)
	for files in by_namespace.values():
		lines += [f"            {path}" for path in files[:DISCARDED_SHOWN]]
		if len(files) > DISCARDED_SHOWN:
			lines.append(f"            and {len(files) - DISCARDED_SHOWN} more in {files[0].split('/')[0]}")
	return lines


def build_plan(
	working_dir: Path,
	template: zipfile.ZipFile,
	datapack: FoundPack | None,
	resource_pack: FoundPack | None,
	*,
	to_python: bool = False,
) -> MigrationPlan:
	""" Everything moving these packs into the template takes, without touching the disk.

	Args:
		datapack:      The pack whose data/ is migrated, possibly the same folder as `resource_pack`.
		resource_pack: The pack whose assets/ is migrated.
		to_python:     Write the datapack's functions, tags and JSON files as Python instead of moving data/ as it is.
	"""
	sources: PythonSources | None = convert_datapack(datapack) if to_python and datapack else None
	packs: list[FoundPack] = list({pack.root: pack for pack in (datapack, resource_pack) if pack}.values())
	icon: Path | None = next((pack.root / "pack.png" for pack in packs if (pack.root / "pack.png").is_file()), None)
	template_icon: str = next((member for member in TEMPLATE_ICONS if member in template.namelist()), TEMPLATE_ICONS[0])

	replaced_icon: str | None = template_icon if icon else None
	template_steps: list[Step] = plan_template_files(working_dir, template, datapack, resource_pack, replaced_icon)
	plugins: tuple[str, ...] = sources.plugins if sources else contrib_plugins(classify(datapack)) if datapack else ()
	beet_yml: str = template.read("beet.yml").decode("utf-8")
	config, config_warnings = plan_config(beet_yml, working_dir, datapack, resource_pack, sources, plugins)
	converted: Path | None = datapack.root / "data" if datapack and sources else None
	moves: list[Step] = plan_moves(working_dir, packs, icon, working_dir / template_icon, converted)
	mcmeta_steps, mcmeta_warnings = plan_mcmeta(working_dir, packs)
	conversion: list[Step] = [ConvertToPython(converted, sources)] if converted and sources else []
	pack_steps: list[Step] = [*moves, *conversion, *mcmeta_steps]
	icon_warnings: list[str] = [
		f"{(pack.root / 'pack.png').relative_to(working_dir).as_posix()} is left in place, the other pack.png becomes the icon"
		for pack in packs if (pack.root / "pack.png").is_file() and pack.root / "pack.png" != icon
	]
	return MigrationPlan(
		working_dir=working_dir,
		steps=(*template_steps, config, *pack_steps, *plan_cleanup(working_dir, packs, pack_steps)),
		warnings=(*config_warnings, *mcmeta_warnings, *icon_warnings),
	)


def plan_template_files(
	working_dir: Path,
	template: zipfile.ZipFile,
	datapack: FoundPack | None,
	resource_pack: FoundPack | None,
	replaced_icon: str | None,
) -> list[Step]:
	""" Which template files are written, and why the others are not. The template never writes over a file. """
	steps: list[Step] = []
	for member in template.namelist():
		if member.endswith("/") or member == "beet.yml":
			continue
		if datapack and member.startswith("src/data/"):
			steps.append(Skip(member, "replaced by your datapack"))
		elif resource_pack and member.startswith("src/assets/"):
			steps.append(Skip(member, "replaced by your resource pack"))
		elif member == replaced_icon:
			steps.append(Skip(member, "replaced by your pack.png"))
		elif (working_dir / member).exists():
			steps.append(Skip(member, "already exists, yours is kept"))
		else:
			steps.append(Extract(member))
	return steps


def plan_config(
	text: str,
	working_dir: Path,
	datapack: FoundPack | None,
	resource_pack: FoundPack | None,
	sources: PythonSources | None = None,
	plugins: tuple[str, ...] = (),
) -> tuple[WriteConfig, list[str]]:
	""" The template's beet.yml with the migrated project's own values, and what is still left to fill in by hand. """
	main_pack: FoundPack | None = datapack or resource_pack
	text, changes, warnings = fill_identity(text, main_pack, datapack.namespaces if datapack else [])

	for plugin in plugins:
		text = add_require_plugin(text, plugin)
		changes.append(f"require: {plugin} added, the pack has files only it loads")

	if datapack and BOLT_REQUIRE.search(text) and not builds(datapack.root, ["bolt", *plugins]) and builds(datapack.root, [*plugins]):
		text = BOLT_REQUIRE.sub("", text)
		changes.append("require: bolt removed")
		warnings.append("The pack builds without bolt but not with it, so bolt left beet.yml: add it back if you write bolt code")

	missing: list[tuple[str, str]] = []
	if sources:
		text, missing, python_changes, python_warnings = plan_python_config(text, sources)
		changes += python_changes
		warnings += python_warnings

	if main_pack and (description := main_pack.description_yaml):
		text, missing = put_config_key(text, "description", description, missing)
		changes.append("description: from pack.mcmeta")
	text = insert_config_keys(text, missing)

	if (
		datapack and resource_pack and datapack.root != resource_pack.root
		and resource_pack.description_yaml not in (None, datapack.description_yaml)
	):
		warnings.append("The resource pack's description differs from the datapack's: beet.yml now uses the datapack's for both")

	if resource_pack and not has_config_key(text, "resource_pack"):
		text = text.rstrip() + "\n" + RESOURCE_PACK_CONFIG
		changes.append("resource_pack: added, the template only builds a datapack")
	return WriteConfig(text, tuple(changes)), warnings


def builds(root: Path, require: list[str]) -> bool:
	""" Whether the datapack at `root` builds with these plugins and mecha, as the template's pipeline runs it. """
	stp.info(f"Checking that the pack builds with {', '.join(require) or 'no plugin'}...")
	try:
		with run_beet({"require": require, "data_pack": {"load": [str(root)]}, "pipeline": ["mecha"]}):
			return True
	except Exception:
		return False


def plan_python_config(text: str, sources: PythonSources) -> tuple[str, list[tuple[str, str]], list[str], list[str]]:
	""" What the generated Python needs in beet.yml: the id it writes under, the pack's version, and its plugin in the pipeline.

	Returns:
		The new config text, the keys it lacks (to insert together), the changes made and the warnings.
	"""
	text, missing = put_config_key(text, "id", json.dumps(sources.namespace), [])
	changes: list[str] = [f"id: {sources.namespace} (the generated Python writes under it)"]
	warnings: list[str] = []
	if sources.version:
		text, missing = put_config_key(text, "version", json.dumps(sources.version), missing)
		changes.append(f"version: {sources.version} (the pack's own version folder)")

	text = add_pipeline_plugin(text, "src.generate")
	changes.append("pipeline: src.generate added, it writes the converted pack")
	if sources.built_by_stewbeet and "stewbeet.plugins.finalyze" not in text:
		warnings.append(
			"StewBeet built this pack, and only the 'basic' template sets up its load and tick again: they will not run on 'minimal'"
		)
	return text, missing, changes, warnings


def fill_identity(text: str, main_pack: FoundPack | None, namespaces: list[str]) -> tuple[str, list[str], list[str]]:
	""" Replace the template's name and id with the pack's, for the templates that set them.

	Returns:
		The new config text, the changes made, and the warnings about what could not be filled in.
	"""
	changes: list[str] = []
	warnings: list[str] = []

	if main_pack and has_config_key(text, "name"):
		text = set_config_key(text, "name", json.dumps(main_pack.root.name, ensure_ascii=False))
		changes.append(f"name: {main_pack.root.name}")

	if has_config_key(text, "id") and len(namespaces) == 1:
		text = set_config_key(text, "id", json.dumps(namespaces[0]))
		changes.append(f"id: {namespaces[0]}")
	elif has_config_key(text, "id"):
		warnings.append(f"Set id in beet.yml to your namespace (found: {', '.join(namespaces) or 'none'})")

	if has_config_key(text, "author"):
		warnings.append("Set author in beet.yml: it still names the template's author")
	return text, changes, warnings


def plan_moves(
	working_dir: Path, packs: list[FoundPack], icon: Path | None, icon_destination: Path, converted: Path | None = None
) -> list[Step]:
	""" data/ and assets/ into src/, and the icon to where the template keeps its own. A `converted` data/ is not moved. """
	src: Path = working_dir / "src"
	moves: list[Move] = [
		Move(pack.root / folder, src / folder)
		for pack in packs
		for folder, present in (("data", pack.has_data), ("assets", pack.has_assets))
		if present and pack.root / folder != converted
	]
	if icon:
		moves.append(Move(icon, icon_destination))
	return [move for move in moves if move.source != move.destination]


def plan_mcmeta(working_dir: Path, packs: list[FoundPack]) -> tuple[list[Step], list[str]]:
	""" A plain pack.mcmeta is folded into beet.yml, a richer one moves to src/ (at most one can). """
	steps: list[Step] = []
	warnings: list[str] = []
	kept: Path | None = None
	for pack in packs:
		mcmeta: Path = pack.root / "pack.mcmeta"
		relative: str = mcmeta.relative_to(working_dir).as_posix()
		if pack.is_plain:
			steps.append(Delete(mcmeta, "beet.yml and StewBeet write it at build time"))
		elif kept is None:
			kept = mcmeta
			if mcmeta != working_dir / "src" / "pack.mcmeta":
				steps.append(Move(mcmeta, working_dir / "src" / "pack.mcmeta"))
			warnings.append(
				f"{relative} holds more than a description and a pack format, so it is kept in src/. "
				"StewBeet still sets its pack_format and description"
			)
			try:
				json.loads(mcmeta.read_text(encoding="utf-8"))
			except json.JSONDecodeError:
				warnings.append(f"{relative} is not valid JSON, which Minecraft accepts and beet does not: fix it before building")
		else:
			warnings.append(f"{relative} is left in place: only one pack.mcmeta can go to src/")
	return steps, warnings


def plan_cleanup(working_dir: Path, packs: list[FoundPack], pack_steps: list[Step]) -> list[Step]:
	""" The pack folders, and their parents, that nothing is left in once the files have moved. Deepest first. """
	leaving: set[Path] = {step.source for step in pack_steps if isinstance(step, Move)}
	leaving |= {step.path for step in pack_steps if isinstance(step, Delete)}
	leaving |= {step.data for step in pack_steps if isinstance(step, ConvertToPython)}
	emptied: list[Path] = [
		pack.root for pack in packs
		if pack.root not in (working_dir, working_dir / "src") and set(pack.root.iterdir()) <= leaving
	]
	# Grows while it is read, so a parent emptied by this very list is checked in turn
	for folder in emptied:
		parent: Path = folder.parent
		if parent != working_dir and parent not in emptied and set(parent.iterdir()) <= set(emptied):
			emptied.append(parent)
	return [RemoveFolder(folder) for folder in emptied]


def add_pipeline_plugin(text: str, plugin: str) -> str:
	""" Add a plugin to the pipeline of a YAML config, right after the project's own `src.setup_definitions` when there is one.

	>>> add_pipeline_plugin('pipeline:\\n    - "mecha"\\n', "src.generate")
	'pipeline:\\n    - "src.generate"\\n    - "mecha"\\n'
	>>> add_pipeline_plugin('pipeline:\\n    - "src.setup_definitions" # mine\\n    - "mecha"\\n', "src.generate")
	'pipeline:\\n    - "src.setup_definitions" # mine\\n    - "src.generate"\\n    - "mecha"\\n'
	"""
	eol: str = "\r\n" if "\r\n" in text else "\n"
	entry: str = f'    - "{plugin}"{eol}'
	if match := re.search(r'^[ ]*- "src\.setup_definitions".*\n', text, re.MULTILINE):
		return text[:match.end()] + entry + text[match.end():]
	if match := re.search(r"^pipeline:[ ]*\r?\n", text, re.MULTILINE):
		return text[:match.end()] + entry + text[match.end():]
	return f"{text.rstrip()}{eol}{eol}pipeline:{eol}{entry}"


def add_require_plugin(text: str, plugin: str) -> str:
	""" Add a plugin to the `require` list of a YAML config, which loads it before the pack is read.

	>>> add_require_plugin('require:\\n    - "bolt"\\n', "beet.contrib.worldgen")
	'require:\\n    - "beet.contrib.worldgen"\\n    - "bolt"\\n'
	"""
	eol: str = "\r\n" if "\r\n" in text else "\n"
	if match := re.search(r"^require:[ ]*\r?\n", text, re.MULTILINE):
		return text[:match.end()] + f'    - "{plugin}"{eol}' + text[match.end():]
	return f'{text.rstrip()}{eol}{eol}require:{eol}    - "{plugin}"{eol}'


def put_config_key(text: str, key: str, value: str, missing: list[tuple[str, str]]) -> tuple[str, list[tuple[str, str]]]:
	""" Set a key the config already has in place, or queue it for `insert_config_keys` when it has not.

	>>> put_config_key('id: "a"\\n', "id", '"b"', [])
	('id: "b"\\n', [])
	>>> put_config_key('id: "a"\\n', "version", '"1"', [])
	('id: "a"\\n', [('version', '"1"')])
	"""
	if has_config_key(text, key):
		return set_config_key(text, key, value), missing
	return text, [*missing, (key, value)]


def insert_config_keys(text: str, entries: list[tuple[str, str]]) -> str:
	""" Add keys together before the first key of a YAML config, above the comments that describe it.

	>>> insert_config_keys('# Header\\n\\n# The output\\noutput: "build"\\n', [("id", '"a"'), ("version", '"1"')])
	'# Header\\n\\nid: "a"\\nversion: "1"\\n\\n# The output\\noutput: "build"\\n'
	"""
	if not entries:
		return text
	eol: str = "\r\n" if "\r\n" in text else "\n"
	lines: list[str] = text.splitlines(keepends=True)
	first: int = next((index for index, line in enumerate(lines) if re.match(r"\w+:", line)), len(lines))
	while first > 0 and lines[first - 1].startswith("#"):
		first -= 1
	block: list[str] = [*(f"{key}: {value}{eol}" for key, value in entries), eol]
	return "".join([*lines[:first], *block, *lines[first:]])


def has_config_key(text: str, key: str) -> bool:
	""" Whether a top-level key is set in a YAML config.

	>>> has_config_key('id: "a"\\n  name: "b"', "name")
	False
	"""
	return re.search(rf"^{key}:", text, re.MULTILINE) is not None


def set_config_key(text: str, key: str, value: str) -> str:
	""" Set a top-level key of a YAML config, keeping every comment. A missing key is appended.

	Args:
		value: Already a YAML value, quotes included.

	>>> set_config_key('id: "a"\\nname: "b"\\n', "id", '"c"')
	'id: "c"\\nname: "b"\\n'
	>>> set_config_key('output: "build"\\n', "description", '"Hi"')
	'output: "build"\\n\\ndescription: "Hi"\\n'
	"""
	if has_config_key(text, key):
		return re.sub(rf"^{key}:.*$", lambda _: f"{key}: {value}", text, count=1, flags=re.MULTILINE)
	return f"{text.rstrip()}\n\n{key}: {value}\n"

