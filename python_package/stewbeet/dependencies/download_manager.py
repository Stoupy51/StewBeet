""" Dynamic dependency download manager for StewBeet.

Downloads official libraries on first use via beet's content-addressed cache
(``ctx.cache["stewbeet"]``).  Three providers are supported:

1. **Smithed API**: ``bs.*`` and ``smithed.*`` libs
2. **Modrinth API**: ``itemio`` (and future Modrinth libs)
3. **Static URLs**: ``common_signals``, ``furnace_nbt_recipes``, etc.
"""
# Imports
from __future__ import annotations

# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

from dataclasses import dataclass

import stouputils as stp
from beet import Context
from stouputils.typing import JsonDict

from ..core.constants import LATEST_MC_VERSION
from .network import cached_json, cached_zip
from .official_libs import OFFICIAL_LIBS

SMITHED_API_BASE: str = "https://api.smithed.dev/v2/packs"
MODRINTH_API_BASE: str = "https://api.modrinth.com/v2"
BUILD_CACHE: dict[str, list[DownloadedLib]] = {}
""" Downloaded libraries of the current build, keyed by cache directory. """


@dataclass(frozen=True, slots=True)
class DownloadedLib:
	lib_ns: str
	name: str
	version: tuple[int, ...]
	datapack_path: str | None
	resource_pack_path: str | None


# Helpers

def mc_tuple(ctx: Context) -> tuple[int, ...]:
	return tuple(int(x) for x in (ctx.minecraft_version or LATEST_MC_VERSION).split(".") if x.isdigit())


def mc_str(ctx: Context) -> str:
	return ctx.minecraft_version or LATEST_MC_VERSION


def lookup_static(lib_data: JsonDict, mc_tup: tuple[int, ...]) -> tuple[tuple[int, ...], str] | None:
	"""Return ``(dep_ver, url)`` for the highest MC key ``<= mc_tup``, or ``None``."""
	best: tuple[tuple[int, ...], tuple[int, ...], str] | None = None
	for (mc_key, dep_ver), url in lib_data.get("static_urls", {}).items():
		if mc_key <= mc_tup and (best is None or mc_key > best[0]):
			best = (mc_key, dep_ver, url)
	return (best[1], best[2]) if best else None


def version_str(ver: list[int] | tuple[int, ...]) -> str:
	return ".".join(str(x) for x in ver)


def parse_version(s: str) -> tuple[int, ...]:
	return tuple(int(x) for x in s.strip("v").split(".") if x.isdigit())


def mc_floats(mc_versions: list[str]) -> list[float]:
	"""Convert MC versions to comparable floats with ``stp.version_to_float``, skipping ``infinite`` and unparsable ones.

	Snapshots of the next version compare as newer than the current release, and release candidates as older:

	>>> old, candidate, release, snapshot = mc_floats(["1.21.11", "26.2-rc1", "26.2", "26.3-snapshot-1", "infinite"])
	>>> old < candidate < release < snapshot
	True
	"""
	floats = (stp.version_to_float(s, error=False) for s in mc_versions if s != "infinite")
	return [f for f in floats if f is not None]


def mc_compatible(versions: list[JsonDict], mc_tup: tuple[int, ...]) -> list[JsonDict]:
	"""Return Smithed versions whose supports list includes mc_tup (exact), falling back to max(supports) <= mc_tup.

	>>> vs = [{"name": "1.1.0", "supports": ["26.3-snapshot-1"]}, {"name": "1.0.0", "supports": ["1.21.11"]}]
	>>> [v["name"] for v in mc_compatible(vs, (26, 2))]
	['1.0.0']
	"""
	mc: float = stp.version_to_float(version_str(mc_tup))
	exact = [v for v in versions if mc in mc_floats(v.get("supports", []))]
	if exact:
		return exact
	return [v for v in versions if (floats := mc_floats(v.get("supports", []))) and max(floats) <= mc]


def modrinth_older_versions(versions: list[JsonDict], mc_ver: str) -> list[JsonDict]:
	"""Return Modrinth versions (order kept) whose game_versions are all <= mc_ver.

	>>> vs = [
	...     {"version_number": "1.11.0", "game_versions": ["26.3"]},
	...     {"version_number": "1.10.1", "game_versions": ["1.21.8", "1.21.11"]},
	... ]
	>>> [v["version_number"] for v in modrinth_older_versions(vs, "26.2")]
	['1.10.1']
	"""
	mc: float = stp.version_to_float(mc_ver)
	return [v for v in versions if (floats := mc_floats(v.get("game_versions", []))) and max(floats) <= mc]


def latest_smithed_compatible(smithed_id: str, versions: list[JsonDict], mc_tup: tuple[int, ...]) -> JsonDict | None:
	"""Return the latest Smithed version compatible with mc_tup, or the latest overall (with a warning) if none is."""
	compat = mc_compatible(versions, mc_tup)
	if not compat and versions:
		stp.warning(f"No Smithed release of '{smithed_id}' supports MC {version_str(mc_tup)} or older; using the latest one anyway.")
	return max(compat or versions, key=lambda v: stp.version_to_float(v.get("name", "0.0.0"), error=False) or 0.0, default=None)


# Providers

def resolve_smithed_lib(ctx: Context, lib_ns: str, lib_data: JsonDict, mc_tup: tuple[int, ...]) -> DownloadedLib | None:
	smithed_id = lib_data.get("smithed_id") or ("bookshelf-" + lib_ns[3:])
	target: str | None = version_str(lib_data["version"]) if "version" in lib_data else None

	data = cached_json(ctx, f"{SMITHED_API_BASE}/{smithed_id}")
	if data is None:
		stp.warning(f"Could not read the Smithed API for '{smithed_id}' (see the failure above). Skipping.")
		return None
	if "versions" not in data:
		stp.warning(f"Smithed API returned no versions for '{smithed_id}'. Skipping.")
		return None

	match: JsonDict | None = pick_smithed_version(smithed_id, data["versions"], target, mc_tup)
	if match is None:
		stp.warning(f"Smithed '{smithed_id}': no versions available. Skipping.")
		return None

	downloads: JsonDict = match.get("downloads", {})
	dp = cached_zip(ctx, downloads.get("datapack", ""))
	rp = cached_zip(ctx, downloads.get("resourcepack", ""))
	if dp is None:
		stp.warning(f"No datapack download for Smithed '{smithed_id}'. Skipping.")
		return None

	ver = parse_version(match["name"])
	lib_data["version"] = list(ver)
	return DownloadedLib(lib_ns, lib_data["name"], ver, str(dp), str(rp) if rp else None)


def pick_smithed_version(smithed_id: str, versions: list[JsonDict], target: str | None, mc_tup: tuple[int, ...]) -> JsonDict | None:
	""" The pinned version when there is one and it exists, else the latest one compatible with the project's Minecraft version. """
	match: JsonDict | None = next((v for v in versions if v.get("name") == target), None) if target else None
	if match is not None:
		return match
	match = latest_smithed_compatible(smithed_id, versions, mc_tup)
	if target and match:
		stp.warning(f"Smithed '{smithed_id}' v{target} not found; using v{match['name']} instead.")
	return match


def modrinth_versions(ctx: Context, slug: str, mc_ver: str) -> list[JsonDict] | None:
	""" The Modrinth versions tagged for this Minecraft version, else those made for an older one, never a newer one.

	Returns:
		None when the API could not be read.
	"""
	base = f"{MODRINTH_API_BASE}/project/{slug}/version"
	versions = cached_json(ctx, f"{base}?game_versions=[%22{mc_ver}%22]&loaders=[%22datapack%22]")
	if versions:
		return versions

	versions = cached_json(ctx, f"{base}?loaders=[%22datapack%22]")
	if not versions:
		return versions

	older = modrinth_older_versions(versions, mc_ver)
	if not older:
		stp.warning(
			f"No Modrinth release of '{slug}' supports MC {mc_ver} or older; "
			f"using the latest one ({versions[0].get('version_number')}) anyway."
		)
	return older or versions


def resolve_modrinth_lib(ctx: Context, lib_ns: str, lib_data: JsonDict, mc_ver: str) -> DownloadedLib | None:
	slug = lib_data["modrinth_slug"]
	versions = modrinth_versions(ctx, slug, mc_ver)
	if versions is None:
		stp.warning(f"Could not read the Modrinth API for '{slug}' (see the failure above). Skipping.")
		return None
	if not versions:
		stp.warning(f"No Modrinth release for '{slug}' (MC {mc_ver}). Skipping.")
		return None

	releases = [v for v in versions if v.get("version_type") == "release"]
	vd: JsonDict = (releases or versions)[0]
	ver = parse_version(vd.get("version_number", "0.0.0"))

	files: list[JsonDict] = vd.get("files", [])
	primary = next((f for f in files if f.get("primary")), files[0] if files else None)
	if not primary:
		stp.warning(f"No download file for Modrinth '{slug}'.")
		return None

	lib_data["version"] = list(ver)
	dp = cached_zip(ctx, primary["url"])
	if dp is None:
		return None
	non_primary = [f for f in files if not f.get("primary")]
	rp = cached_zip(ctx, non_primary[0]["url"]) if non_primary else None

	return DownloadedLib(lib_ns, lib_data["name"], ver, str(dp), str(rp) if rp else None)


def resolve_static_lib(ctx: Context, lib_ns: str, lib_data: JsonDict, mc_tup: tuple[int, ...], mc_ver: str) -> DownloadedLib | None:
	entry = lookup_static(lib_data, mc_tup)
	if entry is None:
		stp.warning(f"No static URL for '{lib_ns}' (MC {mc_ver}). Skipping.")
		return None
	dep_ver, url = entry
	if url == "can't find":
		stp.warning(f"Download URL for '{lib_ns}' (MC {mc_ver}) not yet configured. Skipping.")
		return None

	lib_data["version"] = list(dep_ver)
	dp = cached_zip(ctx, url)
	if dp is None:
		return None
	return DownloadedLib(lib_ns, lib_data["name"], dep_ver, str(dp), None)


# Public entry point

@stp.handle_error
def get_lib_paths(ctx: Context) -> list[DownloadedLib]:
	""" Download all ``is_used`` official libs and return their cached paths.

	Results are memoised per build so weld.py and copy_to_destination can
	both call this without redundant work.
	"""
	cache_key = str(ctx.cache["stewbeet"].directory)
	if cache_key in BUILD_CACHE:
		return BUILD_CACHE[cache_key]

	ctx.cache["stewbeet"].timeout(days=30)
	mc_t = mc_tuple(ctx)
	mc_v = mc_str(ctx)

	# Fetched in parallel, network bound, and the results keep the input order because weld merges packs in this order.
	tasks: list[tuple[str, JsonDict, str]] = lib_tasks(ctx)

	def resolve(task: tuple[str, JsonDict, str]) -> DownloadedLib | None:
		lib_ns, lib_data, source = task
		if source == "smithed":
			return resolve_smithed_lib(ctx, lib_ns, lib_data, mc_t)
		if source == "modrinth":
			return resolve_modrinth_lib(ctx, lib_ns, lib_data, mc_v)
		return resolve_static_lib(ctx, lib_ns, lib_data, mc_t, mc_v)

	resolved: list[DownloadedLib | None] = stp.multithreading(resolve, tasks, max_workers=min(8, len(tasks))) if tasks else []
	results: list[DownloadedLib] = [r for r in resolved if r]

	BUILD_CACHE[cache_key] = results
	return results


def lib_tasks(ctx: Context) -> list[tuple[str, JsonDict, str]]:
	""" Each library to download with its source: the official ones in use, then the `load_dependencies` entries naming a source. """
	sources: tuple[str, ...] = ("smithed", "modrinth", "static")
	tasks: list[tuple[str, JsonDict, str]] = [
		(lib_ns, lib_data, lib_data.get("source", ""))
		for lib_ns, lib_data in OFFICIAL_LIBS.items()
		if lib_data.get("is_used", False) and lib_data.get("source", "") in sources
	]
	load_deps: JsonDict = ctx.meta.get("stewbeet", {}).get("load_dependencies", {})
	for lib_ns, lib_data in load_deps.items():
		source = lib_data.get("source", "")
		if source in sources:
			tasks.append((lib_ns, lib_data, source))
		# An entry with no source is the old format, pinned to an explicit version, with nothing to download
		elif source:
			stp.warning(f"Unknown source '{source}' for load_dependency '{lib_ns}'. Skipping download.")
	return tasks

