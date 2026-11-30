""" Turn a datapack into StewBeet source: functions, JSON files and tags written as Python, one file per folder.

beet classifies every file of the pack. Functions become `write_function` calls, JSON files and tags `write_json_resource`
and `write_tag` calls on the registry beet put them in, and binary files (structures) are copied as they are.
A pack that StewBeet built keeps only what its author wrote: the load tags, the dependency checks and the libraries
bundled in it are written again by StewBeet, while `confirm_load` and `tick` become `write_load_file` and `write_tick_file`.
"""
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import json
import keyword
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import beet
from beet import DataPack, JsonFile, TagFile
from beet.contrib.worldgen import worldgen
from stouputils.typing import JsonDict, JsonList

from .packs import FoundPack

# Constants
VERSION_RE: re.Pattern[str] = re.compile(r"^v\d+\.\d+\.\d+$")
HEADER_RE: re.Pattern[str] = re.compile(r"\A\s*#> [^\n]*\n(?:#[^\n]*\n)*\n?")
BANNED_CODES: tuple[int, ...] = (0x2014, 0x2013, 0x2026, 0xD7, 0x201C, 0x201D, 0x2018, 0x2019)
BANNED_RE: re.Pattern[str] = re.compile(
	"[" + "".join(map(chr, BANNED_CODES)) + f"{chr(0x2190)}-{chr(0x21FF)}{chr(0x2500)}-{chr(0x257F)}]"
)
""" Typography `stouputils check` bans, which the generated files write as `\\u` escapes so the text stays identical. """

PART_SIZE: int = 40
""" Statements per file, beyond which a folder becomes a package of `part_N.py` files. """

INLINE_WIDTH: int = 100
""" Longest a container may be to go on one line. """

MAX_LEVEL: int = 1
""" Levels of a JSON file expanded, one entry per line, counted from its root. See `literal`.

On 6 packs and 40 registries, 1 gives the fewest lines for each of them: 0 and 1 tie, since a whole file seldom fits on its call line,
and 2 costs up to 17 % more lines (advancements) while only shortening a few long lines. """

GENERATED_LOAD_FUNCTIONS: tuple[str, ...] = (
	"main", "secondary", "resolve", "enumerate", "check_dependencies", "valid_dependencies", "tick_verification"
)
GENERATED_TAGS: tuple[str, ...] = ("load", "enumerate", "resolve", "dependencies", "unload")
RESOURCE_LOCATION_RE: re.Pattern[str] = re.compile(r"[a-z0-9_.-]+(?:/[a-z0-9_./-]+)?")
""" A namespace, then a path: the characters Minecraft accepts, so one that is written into Python source cannot hold code. """

# Classes
@dataclass(frozen=True)
class Statement:
	""" One call of a generated writer, with the names its file has to import (`module:Name`, a bare name is from stewbeet). """
	source: str
	needs: frozenset[str]


@dataclass(frozen=True)
class Classified:
	""" A file beet put in a registry, with its JSON read while the temporary copy it came from still existed. """
	owner: str
	registry: str
	""" Beet's attribute for the registry, or a name made from the class when beet only has it once a plugin is enabled. """
	registered: bool
	""" Whether beet has the registry as an attribute of the data pack, `Mem.ctx.data.<registry>`. """
	file_type: type
	key: str
	source: Path
	""" Where the file is in the pack. """
	is_json: bool
	data: object
	""" The parsed JSON, None when the file is not JSON or is not valid JSON. """


@dataclass(frozen=True)
class PythonSources:
	""" What converting a datapack produces, computed in memory: nothing is written until the caller does. """
	files: dict[str, str]
	""" Python files by path relative to `src/`. """
	binaries: tuple[tuple[Path, str], ...]
	""" Files with no Python form: their path in the pack, and where they go relative to `src/`. """
	counts: dict[str, int]
	namespace: str
	version: str
	""" The pack's own version folder without its `v`, empty when it has none. """
	plugins: tuple[str, ...]
	""" The beet plugins the converted files need to be loaded, such as `beet.contrib.worldgen`. """
	built_by_stewbeet: bool
	conflicts: tuple[str, ...]
	""" Why the pack cannot be converted, empty when it can. """
	discarded: tuple[str, ...]
	""" Files of a pack StewBeet built that sit in a namespace other than its own, which StewBeet writes again. """


Chunk = list[Statement]
Folders = dict[tuple[str, ...], Chunk]


# Functions
def convert_datapack(pack: FoundPack) -> PythonSources:
	""" Convert a datapack, without writing anything. """
	data: Path = pack.root.resolve() / "data"
	namespace: str = main_namespace(data)
	links: list[Path] = sorted(link for link in data.rglob("*") if link.is_symlink())
	refusals: list[str] = [f"{link.relative_to(data).as_posix()} is a symbolic link, which is not followed" for link in links]
	if not namespace:
		refusals.append("data/ has no namespace besides minecraft, so there is no id to write the Python under")
	if refusals:
		return PythonSources({}, (), {}, namespace, "", (), built_by_stewbeet=False, conflicts=tuple(refusals), discarded=())

	version: str = next((folder.name[1:] for folder in function_dir(data / namespace).glob("*") if VERSION_RE.match(folder.name)), "")
	converter: Converter = Converter(data, namespace, version)
	converter.add_functions()
	converter.add_resources(classify(pack))
	binaries: tuple[tuple[Path, str], ...] = converter.keep_the_rest()

	files: dict[str, str] = {}
	conflicts: list[str] = []
	for tree, folders in sorted(converter.trees.items()):
		tree_files, tree_conflicts = emit_tree(tree, folders)
		files.update(tree_files)
		conflicts += tree_conflicts
	files["generate.py"] = generate_source(sorted(converter.trees), converter.has_extra)
	plugins: tuple[str, ...] = tuple(sorted(converter.plugins))
	return PythonSources(
		files, binaries, dict(converter.counts), namespace, version, plugins,
		built_by_stewbeet=converter.mode == "stewbeet", conflicts=tuple(conflicts), discarded=converter.discarded(),
	)


class Converter:
	""" Collects what a datapack turns into: statements by tree and folder, and counts of what was done with every file. """

	def __init__(self, data: Path, namespace: str, version: str) -> None:
		self.data: Path = data
		self.namespace: str = namespace
		self.version: str = version
		self.mode: str = pack_mode(data, namespace, version)
		self.templater: Templater = Templater(namespace, version)
		self.counts: Counter[str] = Counter()
		self.trees: dict[str, Folders] = {}
		self.handled: set[Path] = set()
		self.known: set[Path] = set()
		self.unwritable: set[Path] = set()
		""" Files that cannot become Python: a name that is not a resource location, or text that is not UTF-8. """
		self.has_extra: bool = False
		self.plugins: set[str] = set()

	def discarded(self) -> tuple[str, ...]:
		""" The files of a namespace other than the pack's own, which StewBeet writes again for a pack it built. """
		if self.mode != "stewbeet":
			return ()
		relatives: list[Path] = [file.relative_to(self.data) for file in self.data.rglob("*") if file.is_file()]
		return tuple(sorted(file.as_posix() for file in relatives if file.parts[0] not in (self.namespace, "minecraft")))

	def add(self, tree: str, owner: str, parts: tuple[str, ...], statement: Statement) -> None:
		prefix: tuple[str, ...] = () if owner == self.namespace else (owner,)
		self.trees.setdefault(tree, {}).setdefault(prefix + parts[:-1], []).append(statement)

	def split_version(self, owner: str, parts: tuple[str, ...]) -> tuple[tuple[str, ...], bool]:
		""" The path parts without the pack's own `v1.2.3` folder, and whether there was one. """
		versioned: bool = owner == self.namespace and bool(self.version) and parts[0] == f"v{self.version}"
		return (parts[1:] if versioned else parts), versioned

	def add_functions(self) -> None:
		for pack_namespace in sorted(folder for folder in self.data.iterdir() if function_dir(folder).is_dir()):
			for file in sorted(function_dir(pack_namespace).rglob("*.mcfunction")):
				self.add_function(pack_namespace, file)

	def add_function(self, pack_namespace: Path, file: Path) -> None:
		relative: Path = file.relative_to(function_dir(pack_namespace)).with_suffix("")
		parts, versioned = self.split_version(pack_namespace.name, relative.parts)
		path: str = "/".join(parts)
		if not RESOURCE_LOCATION_RE.fullmatch(f"{pack_namespace.name}/{relative.as_posix()}"):
			self.unwritable.add(file)
			return

		if is_generated(self.mode, self.namespace, pack_namespace.name, "function", f"v/{path}" if versioned else path):
			self.handled.add(file)
			self.counts["generated by StewBeet"] += 1
			return

		try:
			text: str = file.read_text(encoding="utf-8")
		except UnicodeDecodeError:
			self.unwritable.add(file)
			return
		self.handled.add(file)
		statement: Statement = function_statement(
			path, pack_namespace.name, versioned, self.namespace, text, self.templater, helpers=self.mode == "stewbeet"
		)
		self.add("functions", pack_namespace.name, parts, statement)
		self.counts["functions"] += 1

	def add_resources(self, classified: list[Classified]) -> None:
		self.plugins.update(contrib_plugins(classified))
		for item in classified:
			self.known.add(item.source)
			parts, versioned = self.split_version(item.owner, tuple(item.key.split("/")))
			if not RESOURCE_LOCATION_RE.fullmatch(f"{item.owner}/{item.key}"):
				self.unwritable.add(item.source)
			elif is_generated(self.mode, self.namespace, item.owner, item.registry, "/".join(parts)):
				self.handled.add(item.source)
				self.counts["generated by StewBeet"] += 1
			elif item.is_json and item.data is not None:
				self.handled.add(item.source)
				statement: Statement = resource_statement(
					item.registry, item.registered, item.file_type, item.owner, parts, versioned,
					self.namespace, item.data, self.templater
				)
				self.add(item.registry, item.owner, parts, statement)
				self.counts[item.registry] += 1

	def keep_the_rest(self) -> tuple[tuple[Path, str], ...]:
		""" Whatever beet did not turn into a statement is copied: to `src/data/` for binaries beet knows, loaded from there at build.

		Files of a kind beet has no registry for go to `src/extra/` since beet drops them, and so do files that cannot become Python.
		The generated plugin adds them back to their namespace's extra files.
		"""
		rest: list[Path] = [file for file in self.data.rglob("*") if file.is_file() and file not in self.handled]
		binaries: list[tuple[Path, str]] = []
		for file in sorted(rest):
			relative: Path = file.relative_to(self.data)
			is_source_map: bool = file.suffix == ".map" and self.mode == "stewbeet"
			if is_source_map or is_generated(self.mode, self.namespace, relative.parts[0], "other", ""):
				self.counts["generated by StewBeet"] += 1
				continue
			if file in self.unwritable:
				label: str = "with a name or text Python cannot hold"
			else:
				label = "of a kind beet does not know" if file not in self.known and len(relative.parts) >= 3 else "kept as they are"
			is_extra: bool = label != "kept as they are"
			binaries.append((file, f"{'extra' if is_extra else 'data'}/{relative.as_posix()}"))
			self.counts[label] += 1
			self.has_extra |= is_extra
		return tuple(binaries)


def classify(pack: FoundPack) -> list[Classified]:
	""" Every file beet puts in a registry, functions excluded.

	Beet loads a copy of data/ next to a pack.mcmeta it can parse: Minecraft accepts some pack.mcmeta files that beet rejects.
	"""
	data: Path = pack.root.resolve() / "data"
	classified: list[Classified] = []
	with tempfile.TemporaryDirectory() as folder:
		shutil.copytree(data, Path(folder) / "data", symlinks=True)
		mcmeta: dict[str, object] = {"pack": {"pack_format": pack.mcmeta.get("pack", {}).get("pack_format", 48), "description": ""}}
		(Path(folder) / "pack.mcmeta").write_text(json.dumps(mcmeta), encoding="utf-8")
		loaded: DataPack = DataPack()
		worldgen(loaded)
		loaded.load(folder)
		for namespace_name, namespace in loaded.items():
			for file_type, container in namespace.items():
				if file_type is beet.Function:
					continue
				for key, file in container.items():
					loaded_path: Path = Path(cast("beet.File[object, object]", file).source_path or "").resolve()
					source: Path = data.parent / loaded_path.relative_to(Path(folder).resolve())
					is_json: bool = isinstance(file, JsonFile | TagFile)
					registry: str = namespace.field_map.get(file_type, "")
					data_of: object = parsed(file) if is_json else None
					name: str = registry or snake_case(file_type.__name__)
					classified.append(Classified(namespace_name, name, bool(registry), file_type, key, source, is_json, data_of))
	return classified


def snake_case(name: str) -> str:
	""" A class name as a folder name.

	>>> snake_case("WorldgenTemplatePool")
	'worldgen_template_pool'
	"""
	return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def contrib_plugins(classified: list[Classified]) -> tuple[str, ...]:
	""" The beet plugins whose file types these files use: beet only loads them once the plugin is required. """
	modules: set[str] = {item.file_type.__module__ for item in classified if item.file_type.__module__.startswith("beet.contrib.")}
	return tuple(sorted(modules))


def parsed(file: JsonFile | TagFile) -> object | None:
	""" The parsed content of a JSON file, None when it is not valid JSON or holds a NaN or Infinity, which is then kept as it is. """
	try:
		json.dumps(file.data, allow_nan=False)
		return file.data
	except (beet.DeserializationError, ValueError):
		return None


def function_dir(namespace: Path) -> Path:
	""" `function` since 1.21, `functions` before. """
	return namespace / "function" if (namespace / "function").is_dir() else namespace / "functions"


def main_namespace(data: Path) -> str:
	""" The namespace with the most functions, or the most files when none has a function. Empty when only minecraft has files. """
	namespaces: list[Path] = [folder for folder in data.iterdir() if folder.is_dir()]
	counts: dict[str, int] = {folder.name: sum(1 for _ in function_dir(folder).rglob("*.mcfunction")) for folder in namespaces}
	if not any(counts.values()):
		others: list[Path] = [folder for folder in namespaces if folder.name != "minecraft"]
		counts = {folder.name: sum(1 for file in folder.rglob("*") if file.is_file()) for folder in others}
	return max(counts, key=lambda name: counts[name], default="")


def pack_mode(data: Path, namespace: str, version: str) -> str:
	""" `stewbeet` for a pack StewBeet built, empty for the others, whose Lantern Load files stay as they are. """
	secondary: Path = function_dir(data / namespace) / f"v{version}" / "load" / "secondary.mcfunction"
	is_built: bool = (data / "load" / "function" / "_private" / "init.mcfunction").is_file() and bool(version) and secondary.is_file()
	return "stewbeet" if is_built else ""


def is_generated(mode: str, namespace: str, owner: str, kind: str, path: str) -> bool:
	""" Whether StewBeet writes this itself, which a pack it built carries: its dependency checks, load tags and bundled libraries. """
	if mode != "stewbeet":
		return False
	if owner not in (namespace, "minecraft"):
		return True
	if kind == "function":
		return re.fullmatch(rf"v/(load/({'|'.join(GENERATED_LOAD_FUNCTIONS)})|unload.*)", path) is not None
	if kind == "function_tags":
		return (owner == "minecraft" and path in ("load", "tick")) or (owner == namespace and path in GENERATED_TAGS)
	return False


class Templater:
	""" Turns the project namespace and version into `{ns}` and `v{version}` inside a string.

	>>> templater = Templater("mgs", "5.4.4")
	>>> templater.apply('function mgs:v5.4.4/x {"a": 1}')
	'function {ns}:v{version}/x {{"a": 1}}'
	>>> templater.applies("tellraw @a mgs.data"), templater.applies("plain text")
	(True, False)
	"""

	def __init__(self, namespace: str, version: str) -> None:
		self.namespace: re.Pattern[str] = re.compile(rf"(?<![\w-]){re.escape(namespace)}(?=[:.])")
		self.pack_version: re.Pattern[str] = re.compile(rf"\bv{re.escape(version)}\b" if version else "(?!x)x")

	def applies(self, text: str) -> bool:
		return bool(self.namespace.search(text) or self.pack_version.search(text))

	def apply(self, text: str) -> str:
		text = text.replace("{", "{{").replace("}", "}}")
		return self.pack_version.sub("v{version}", self.namespace.sub("{ns}", text))


def module_name(folder: str) -> str:
	""" A folder name made importable.

	>>> module_name("1v1"), module_name("async"), module_name("a-b"), module_name("ok")
	('_1v1', 'async_', 'a_b', 'ok')
	"""
	name: str = re.sub(r"\W", "_", folder)
	if name[0].isdigit():
		return f"_{name}"
	return f"{name}_" if keyword.iskeyword(name) else name


def escape_banned(text: str) -> str:
	return BANNED_RE.sub(lambda match: f"\\u{ord(match.group()):04x}", text)


def function_text(text: str, templater: Templater) -> tuple[str, bool]:
	""" The body of a triple-quoted string, and whether it holds `{ns}` or `{version}`. """
	text = HEADER_RE.sub("", text.replace("\r\n", "\n"), count=1).strip("\n")
	text = escape_banned(text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"'))
	return (templater.apply(text), True) if templater.applies(text) else (text, False)


def string_literal(text: str, templater: Templater) -> str:
	inner: str = escape_banned(json.dumps(text, ensure_ascii=False)[1:-1])
	return f'f"{templater.apply(inner)}"' if templater.applies(inner) else f'"{inner}"'


def inline(value: object, templater: Templater) -> str:
	""" A JSON value as Python source on one line. """
	if isinstance(value, dict):
		mapping: JsonDict = cast(JsonDict, value)
		return "{" + ", ".join(f"{string_literal(name, templater)}: {inline(item, templater)}" for name, item in mapping.items()) + "}"
	if isinstance(value, list):
		return "[" + ", ".join(inline(item, templater) for item in cast(JsonList, value)) + "]"
	return string_literal(value, templater) if isinstance(value, str) else repr(value)


def is_collapsible(value: JsonDict | JsonList, level: int, max_level: int) -> bool:
	""" Whether a container at `level` may go on one line when it fits: `max_level` or deeper, or one that holds no container. """
	items: list[object] = list(value.values()) if isinstance(value, dict) else value
	is_leaf: bool = not any(isinstance(item, dict | list) for item in items)
	return level >= max_level or (is_leaf and (level > 0 or isinstance(value, list)))


def literal(value: object, templater: Templater, depth: int, max_level: int, used: int = 0) -> str:
	""" A JSON value as Python source, `depth` being the tabs its line is indented by and `used` the columns before it on its line.

	A container goes on one line when it fits in `INLINE_WIDTH` columns and is either `max_level` levels below the root or deeper,
	or holds no container itself (the root of a file only if it is a list, as for a tag). The other levels are expanded,
	one entry per line.

	>>> literal({"a": [1, 2], "b": {"c": {"d": 1}}}, Templater("x", ""), 1, 1)
	'{\\n\\t\\t"a": [1, 2],\\n\\t\\t"b": {"c": {"d": 1}},\\n\\t}'
	>>> literal({"a": {"b": {"c": 1}}}, Templater("x", ""), 1, 3)
	'{\\n\\t\\t"a": {\\n\\t\\t\\t"b": {"c": 1},\\n\\t\\t},\\n\\t}'
	"""
	if not isinstance(value, dict | list):
		return string_literal(value, templater) if isinstance(value, str) else repr(value)
	container: JsonDict | JsonList = cast(JsonDict | JsonList, value)
	if not container:
		return "{}" if isinstance(container, dict) else "[]"

	flat: str = inline(container, templater)
	if used + 4 * depth + len(flat) <= INLINE_WIDTH and is_collapsible(container, depth - 1, max_level):
		return flat

	indent: str = "\t" * (depth + 1)
	if isinstance(container, dict):
		entries: list[str] = []
		for name, item in container.items():
			entries.append(f"{indent}{string_literal(name, templater)}: {literal(item, templater, depth + 1, max_level)},\n")
		return "{\n" + "".join(entries) + "\t" * depth + "}"
	return "[\n" + "".join(f"{indent}{literal(item, templater, depth + 1, max_level)},\n" for item in container) + "\t" * depth + "]"


def path_literal(owner: str, parts: tuple[str, ...], versioned: bool, namespace: str) -> str:
	path: str = "/".join(parts)
	if owner != namespace:
		return f'"{owner}:{path}"'
	return f'f"{{ns}}:v{{version}}/{path}"' if versioned else f'f"{{ns}}:{path}"'


def class_need(file_type: type) -> str:
	return f"beet:{file_type.__name__}" if hasattr(beet, file_type.__name__) else f"{file_type.__module__}:{file_type.__name__}"


def function_statement(
	path: str, owner: str, versioned: bool, namespace: str, text: str, templater: Templater, helpers: bool
) -> Statement:
	""" `helpers` is set for a pack StewBeet built, whose load and tick functions go through StewBeet's own writers. """
	body, is_f = function_text(text, templater)
	prefix: str = "f" if is_f else ""
	if helpers and versioned and path in ("load/confirm_load", "tick"):
		helper: str = "write_load_file" if path == "load/confirm_load" else "write_tick_file"
		return Statement(f'\t{helper}({prefix}"""\n{body}\n""")\n', frozenset({helper}))
	if versioned:
		return Statement(f'\twrite_versioned_function("{path}", {prefix}"""\n{body}\n""")\n', frozenset({"write_versioned_function"}))
	target: str = f'f"{{ns}}:{path}"' if owner == namespace else f'"{owner}:{path}"'
	return Statement(f'\twrite_function({target}, {prefix}"""\n{body}\n""")\n', frozenset({"write_function"}))


def resource_statement(
	registry: str,
	registered: bool,
	file_type: type,
	owner: str,
	parts: tuple[str, ...],
	versioned: bool,
	namespace: str,
	data: object,
	templater: Templater,
) -> Statement:
	target: str = path_literal(owner, parts, versioned, namespace)
	container: str = f"Mem.ctx.data.{registry}" if registered else f"Mem.ctx.data[{file_type.__name__}]"
	needed_class: str = class_need(file_type)
	class_name: str = file_type.__name__
	fields: JsonDict = cast(JsonDict, data) if isinstance(data, dict) else {}
	values: object = fields.get("values") if set(fields) == {"values"} else None
	if issubclass(file_type, TagFile) and values is not None:
		prefix: str = f"write_tag({target}, {container}, values="
		source: str = f"\t{prefix}{literal(values, templater, 1, MAX_LEVEL, len(prefix))})\n"
		return Statement(source, frozenset({"write_tag", "Mem", *(() if registered else (needed_class,))}))
	prefix = f"write_json_resource({container}, {class_name}, {target}, "
	source = f"\t{prefix}{literal(cast(object, data), templater, 1, MAX_LEVEL, len(prefix))})\n"
	return Statement(source, frozenset({"write_json_resource", needed_class, "Mem"}))


def order_names(names: set[str]) -> list[str]:
	""" Classes first, then functions, each alphabetical: the order ruff sorts a `from` import in. """
	return sorted(names, key=lambda name: (not name[0].isupper(), name))


def natural(text: str) -> list[object]:
	return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", text)]


def imports_of(needs: set[str], relative: list[str]) -> str:
	modules: dict[str, set[str]] = {}
	for need in needs:
		module, _, name = need.rpartition(":")
		modules.setdefault(module or "stewbeet", set()).add(name)
	third_party: str = "".join(f"from {module} import {', '.join(order_names(names))}\n" for module, names in sorted(modules.items()))
	local: str = "".join(f"{line}\n" for line in sorted(relative, key=lambda line: natural(line.split()[1])))
	return "\n# Imports\n" + third_party + ("\n" if third_party and local else "") + local


def writer_source(name: str, chunk: Chunk) -> tuple[str, set[str]]:
	body: str = "\n".join(statement.source for statement in chunk)
	needs: set[str] = {need for statement in chunk for need in statement.needs}
	variables: str = "".join(
		f"\t{variable}: str = Mem.ctx.project_{field}\n"
		for variable, field, token in (("ns", "id", "{ns}"), ("version", "version", "{version}"))
		if token in body
	)
	if variables:
		needs.add("Mem")
	return f"def {name}() -> None:\n{variables}{chr(10) if variables else ''}{body}", needs


def emit_tree(tree: str, folders: Folders) -> tuple[dict[str, str], list[str]]:
	""" One Python file per folder with no subfolder, one package per folder that has some, and the folders that would share a file.

	Paths are relative to `src/`.
	"""
	children: dict[tuple[str, ...], set[str]] = {}
	for key in folders:
		for depth in range(len(key)):
			children.setdefault(key[:depth], set()).add(key[depth])

	files: dict[str, str] = {}
	conflicts: list[str] = []
	modules: dict[tuple[str, ...], list[tuple[str, ...]]] = {}
	for key in sorted({path[:depth] for path in folders for depth in range(len(path) + 1)}):
		modules.setdefault(tuple(module_name(part) for part in key), []).append(key)
		sub: list[str] = sorted(module_name(child) for child in children.get(key, ()))
		entries: Chunk = folders.get(key, [])
		part_count: int = -(-len(entries) // PART_SIZE)
		clashing: set[str] = {f"part_{number}" for number in range(1, part_count + 1)} & set(sub) if part_count > 1 else set()
		conflicts += [f"{tree}/{'/'.join(key)} has more than {PART_SIZE} files and a folder named {name}" for name in sorted(clashing)]
		files.update(folder_files(tree, key, entries, sub))

	for keys in modules.values():
		if len(keys) > 1:
			names: str = " and ".join("/".join((tree, *key)) for key in keys)
			conflicts.append(f"the folders {names} would be written to the same Python file")
	return files, conflicts


def folder_files(tree: str, key: tuple[str, ...], entries: Chunk, sub: list[str]) -> dict[str, str]:
	""" The Python file of one folder, with `part_N.py` files beside it when it holds more statements than PART_SIZE. """
	chunks: list[Chunk] = [entries[start:start + PART_SIZE] for start in range(0, len(entries), PART_SIZE)]
	safe: tuple[str, ...] = tuple(module_name(part) for part in key)
	name: str = "_".join(safe) or tree

	# A folder with no subfolder and a single chunk is one file named after it, the others are packages
	is_file: bool = bool(key) and not sub and len(chunks) <= 1
	folder: str = "/".join((tree, *(safe[:-1] if is_file else safe)))
	module: str = f"{folder}/{safe[-1]}.py" if is_file else f"{folder}/__init__.py"

	files: dict[str, str] = {}
	relative: list[str] = [f"from .{child} import generate as generate_{child}" for child in sub]
	writers: list[str] = []
	needs: set[str] = set()
	calls: list[str] = []
	if len(chunks) == 1:
		writer, writer_needs = writer_source(f"write_{name}", chunks[0])
		writers.append(writer)
		needs |= writer_needs
		calls.append(f"write_{name}")
	for number, chunk in enumerate(chunks if len(chunks) > 1 else (), 1):
		writer, writer_needs = writer_source(f"write_{name}_{number}", chunk)
		files[f"{folder}/part_{number}.py"] = f"{imports_of(writer_needs, [])}\n\n# Functions\n{writer.rstrip()}\n\n"
		relative.append(f"from .part_{number} import write_{name}_{number}")
		calls.append(f"write_{name}_{number}")

	run: str = "".join(f"\t{call}()\n" for call in calls)
	run_children: str = "".join(f"\tgenerate_{child}()\n" for child in sub)
	body: str = "".join(f"{writer}\n\n" for writer in writers)
	generate: str = f"def generate() -> None:\n{run}{run_children}"
	files[module] = f"{imports_of(needs, relative)}\n\n# Functions\n{body}{generate}".rstrip("\n") + "\n\n"
	return files


EXTRA_FILES_SOURCE: str = """
# Files of a kind beet has no registry for sit in src/extra/ under their namespace, and are written as they are
def add_extra_files(ctx: Context) -> None:
	root: Path = ctx.directory / "src" / "extra"
	for file in (path for path in root.rglob("*") if path.is_file()):
		namespace, _, key = file.relative_to(root).as_posix().partition("/")
		ctx.data[namespace].extra[key] = File(source_path=file)
"""
""" Added to the generated plugin when the pack has files of a kind beet does not know. """


def generate_source(trees: list[str], has_extra: bool) -> str:
	""" The beet plugin that runs every generated tree. """
	imports: str = "".join(f"from .{tree} import generate as generate_{tree}\n" for tree in trees)
	calls: str = "".join(f"\tgenerate_{tree}()\n" for tree in trees) + ("\tadd_extra_files(ctx)\n" if has_extra else "")
	standard: str = "from pathlib import Path\n\n" if has_extra else ""
	third_party: str = f"from beet import Context{', File' if has_extra else ''}\nfrom stewbeet import Mem\n"
	entry: str = f"# Main entry point\ndef beet_default(ctx: Context) -> None:\n\tMem.ctx = ctx\n{calls}"
	sections: list[str] = [*([EXTRA_FILES_SOURCE.strip("\n") + "\n"] if has_extra else []), entry]
	head: str = f"\n# Imports\n{standard}{third_party}{chr(10) + imports if imports else ''}"
	return head + "".join(f"\n\n{section}" for section in sections) + "\n"

