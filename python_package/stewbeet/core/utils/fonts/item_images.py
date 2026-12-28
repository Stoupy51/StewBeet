""" Per-item PNG renders, the image source behind every item glyph.

Three kinds of item ids resolve differently: project items are rasterized from their resource pack model with ``model_resolver``,
``minecraft:`` items are downloaded from the wiki, and items belonging to any other pack are read from disk (the project is expected to
drop them there itself).

The resulting folder is shared by every consumer, so an item is only ever rendered once per build.
"""
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import os
import shutil
import threading
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING, cast

import stouputils as stp
from beet import Model
from stouputils.typing import JsonDict

from ...__memory__ import Mem
from ...cls.items.item import Item
from ...cls.recipes.recipe import RecipeBase
from ...constants import (
	DOWNLOAD_TIMEOUT,
	DOWNLOAD_VANILLA_ASSETS_RAW,
	DOWNLOAD_VANILLA_ASSETS_SOURCE,
	DOWNLOAD_VANILLA_ASSETS_SPECIAL_RAW,
)

if TYPE_CHECKING:
	import requests

# Constants
DEFAULT_ISO_RENDERS_PATH: str = "manual_cache/items"
""" Folder used when neither 'iso_renders_path' nor the deprecated 'manual.cache_path' is configured. """

# Thread-local requests session: reuses HTTP connections (TLS handshakes dominate
# the texture download time otherwise, since each item tries up to 6 URLs).
THREAD_LOCALS = threading.local()


# Path resolution
def iso_renders_path() -> str:
	""" Folder holding the per-item PNG renders.

	Reads ``meta.stewbeet.iso_renders_path``, falling back to the deprecated
	``meta.stewbeet.manual.cache_path`` suffixed with ``/items`` so existing projects keep their folder.

	Returns:
		str: Path to the renders folder, e.g. ``"manual_cache/items"``.
	"""
	stewbeet: JsonDict = Mem.ctx.meta.get("stewbeet", {})
	explicit: str = stewbeet.get("iso_renders_path", "")
	if explicit:
		return stp.clean_path(explicit)

	legacy: str = stewbeet.get("manual", {}).get("cache_path", "")
	if legacy:
		stp.warning(
			"'meta.stewbeet.manual.cache_path' is deprecated, use 'meta.stewbeet.iso_renders_path' instead "
			f"(currently falling back to '{legacy}/items'). Everything else the manual cached now lives in '.beet_cache'."
		)
		return stp.clean_path(f"{legacy}/items")
	return DEFAULT_ISO_RENDERS_PATH


def item_image_path(item_id: str) -> str:
	""" Path of the PNG backing an item id, whether it exists yet or not.

	Args:
		item_id: Fully qualified item id, e.g. ``"minecraft:stone"``.
	Returns:
		str: Path inside the renders folder, e.g. ``"manual_cache/items/minecraft/stone.png"``.
	"""
	namespace, name = item_id.split(":", 1)
	return f"{iso_renders_path()}/{namespace}/{name}.png"


# Vanilla texture download
def get_session() -> requests.Session:
	""" HTTP session of the current thread, created on first use.

	`requests` is imported here rather than at module level, since this module is reachable from the top-level ``stewbeet`` package
	and the HTTP stack costs a fifth of a second on every build, even one that downloads no texture.
	"""
	import requests

	session: requests.Session | None = getattr(THREAD_LOCALS, "session", None)
	if session is None:
		session = requests.Session()
		THREAD_LOCALS.session = session
	return session


def download_item(path: str, item: str, cache_assets: bool, destination: str = "") -> None:
	""" Put a vanilla item texture in the renders, downloading it from the wiki unless the beet cache already holds it.

	The download stays in the cache, so `stewbeet clean` can empty the renders and the next build only copies back what it uses.
	"""
	if not destination:
		destination = f"{path}/minecraft/{item}.png"
	if os.path.exists(destination) and cache_assets:
		return

	downloaded: Path = Mem.ctx.cache["stewbeet"].directory / "vanilla_renders" / f"{item}.png"
	if not (cache_assets and downloaded.is_file()):
		content: bytes | None = fetch_vanilla_render(item)
		if content is None:
			stp.warning(f"Failed to download texture for '{item}', please add it manually to '{destination}'")
			stp.warning(f"Suggestion link: '{DOWNLOAD_VANILLA_ASSETS_SOURCE}'")
			return
		downloaded.parent.mkdir(parents=True, exist_ok=True)
		downloaded.write_bytes(content)

	with stp.super_open(destination, "wb") as file:
		file.write(downloaded.read_bytes())


def fetch_vanilla_render(item: str) -> bytes | None:
	""" The PNG the wiki renders for a vanilla item, None when none of its links has one. """
	import requests

	session: requests.Session = get_session()
	for base_link in (DOWNLOAD_VANILLA_ASSETS_SPECIAL_RAW, DOWNLOAD_VANILLA_ASSETS_RAW):
		for folder in ["item", "block", "items"]:
			try:
				response = session.get(f"{base_link}/{folder}/{item}.png", timeout=DOWNLOAD_TIMEOUT)
			except requests.RequestException:
				continue
			if response.status_code == 200:
				return response.content
	return None


def download_vanilla_textures(path: str, used_vanilla_items: set[str], cache_assets: bool) -> None:
	""" Download vanilla item textures from the wiki using multithreading. """
	if not used_vanilla_items:
		return
	args = [(path, item, cache_assets) for item in used_vanilla_items]
	stp.multithreading(download_item, args, use_starmap=True, max_workers=min(32, len(used_vanilla_items)))


def collect_used_vanilla_items() -> set[str]:
	""" Collect all vanilla items referenced in recipes across all definitions. """
	return {
		item.split(":")[1]
		for definition in Mem.definitions
		for recipe in Item.from_id(definition).recipes
		for item in recipe_items(recipe)
	}


def recipe_items(recipe: RecipeBase) -> list[str]:
	""" The item ids a recipe names, its ingredients and its result, tags left out. """
	ingredients: list[JsonDict] = []
	if recipe.get("ingredients"):
		listed = recipe["ingredients"]
		ingredients = list(cast(dict[str, JsonDict], listed).values()) if isinstance(listed, dict) else listed
	elif recipe.get("ingredient"):
		ingredients = [recipe["ingredient"]]
	result: JsonDict = recipe.get("result") or {}
	named: list[str] = [ingredient["item"] for ingredient in ingredients if "item" in ingredient]
	return named + ([result["item"]] if result.get("item") else [])


# Project item rendering
def build_model_resolver_queue(path: str, ns: str, cache_assets: bool, only: Iterable[str] | None = None) -> dict[str, str | Item]:
	""" Build the queue of items that need iso renders generated.

	A StewBeet definition knows which model backs its item. Without one, the conventional
	``item/<id>`` model of the resource pack is used instead, so a plain beet project gets its items
	rendered too rather than having to supply the PNGs by hand.

	Args:
		path:         Renders folder.
		ns:           Project namespace.
		cache_assets: Skip items whose PNG already exists.
		only:         Restrict to these item ids, or None for every definition.
	Returns:
		dict[str, str | Item]: Mapping of destination PNG path to what `render_source` answers for the item.
	"""
	for_model_resolver: dict[str, str | Item] = {}
	for item in (Mem.definitions.keys() if only is None else only):
		destination: str = f"{path}/{ns}/{item}.png"
		if os.path.exists(destination) and cache_assets:
			continue
		source: str | Item | None = render_source(item, ns)
		if source is not None:
			for_model_resolver[destination] = source
	return for_model_resolver


def render_source(item: str, ns: str) -> str | Item | None:
	""" What model_resolver renders an item from, None when there is nothing to render.

	Returns:
		The definition when its "item_model" component is user-set or its item model holds tints, else the resource pack model path.
	"""
	rp_path: str
	model: Model | None
	if item in Mem.definitions:
		obj = Item.from_id(item)
		if not obj.components.get("item_model"):
			return None
		if obj.item_model != obj.generated_item_model:
			# Vanilla item models are not in the project pack, model_resolver reads them from the game assets
			return obj if obj.item_model.namespace == "minecraft" or obj.item_model.exists() else None

		definition = obj.generated_item_model.get()
		if definition is not None and '"tints"' in definition.text:
			return obj

		rp_path = obj.model
		model = obj.model.get()
	else:
		rp_path = f"{ns}:item/{item}"
		model = Mem.ctx.assets[ns].models.get(f"item/{item}")

	# ".data" rather than ".get_content()": a model loaded from the resource pack is still raw text
	return rp_path if model is not None and model.data.get("textures", None) is not None else None


def run_model_resolver(for_model_resolver: dict[str, str | Item]) -> None:
	""" Run the model resolver to generate iso renders for a queue built by `build_model_resolver_queue`. """
	any_atlas_used: bool = "before_format_73" in Mem.ctx.assets.overlays._wrapped  # pyright: ignore[reportPrivateUsage]
	if any_atlas_used:
		legacy_atlases = Mem.ctx.assets.overlays["before_format_73"]["minecraft"].atlases
		Mem.ctx.assets["minecraft"].atlases["temporary_stewbeet"] = legacy_atlases["blocks"]

	stp.debug(f"Generating iso renders for {len(for_model_resolver)} items, this may take a while...")
	with stp.MeasureTime(message="Generated iso renders for all items"):
		from model_resolver.item_model.item import Item as ModelResolverItem
		from model_resolver.render import Render as ModelResolverRender
		from model_resolver.utils import resolve_key

		Mem.ctx.meta.setdefault("model_resolver", {}).setdefault("gui_lighting", "studio")
		render = ModelResolverRender(Mem.ctx)  # pyright: ignore[reportCallIssue]
		for dst_path, source in for_model_resolver.items():
			if isinstance(source, str):
				render.add_model_task(source, path_save=dst_path, animation_mode="one_file")
				continue

			# The items/ definition conditions test namespaced keys, as "minecraft:dyed_color" in components
			components: JsonDict = {resolve_key(key): value for key, value in source.components.items()}
			resolver_item = ModelResolverItem(id=source.base_item, components=components)
			render.add_item_task(resolver_item, path_save=Path(dst_path), animation_mode="one_file")
		render.run()

	if any_atlas_used:
		del Mem.ctx.assets["minecraft"].atlases["temporary_stewbeet"]


def copy_painting_textures(path: str, ns: str, cache_assets: bool) -> None:
	""" Download and copy painting textures for custom painting items. """
	last_painting_path: str = ""
	for item, data in Mem.definitions.items():
		if data["id"] == "minecraft:painting" and not data.get("item_model"):
			if not last_painting_path:
				last_painting_path = f"{path}/{ns}/{item}.png"
				download_item(path, "painting", cache_assets, last_painting_path)
			else:
				shutil.copy(last_painting_path, f"{path}/{ns}/{item}.png")


def generate_all_iso_renders(
	renders_path: str = "",
	project_id: str = "",
	cache_assets: bool = True,
	ignore_vanilla: bool = False,
	ignore_painting: bool = False,
) -> None:
	""" Generate iso renders for every item plus download referenced vanilla textures.

	Args:
		renders_path:    Renders folder, defaults to :func:`iso_renders_path`.
		project_id:      Project namespace, defaults to the context one.
		cache_assets:    Skip items whose PNG already exists.
		ignore_vanilla:  Skip downloading the vanilla textures used by recipes.
		ignore_painting: Skip copying the painting textures.
	"""
	ns: str = project_id or Mem.ctx.project_id
	path: str = renders_path or iso_renders_path()
	os.makedirs(f"{path}/{ns}", exist_ok=True)

	for_model_resolver = build_model_resolver_queue(path, ns, cache_assets)
	if for_model_resolver:
		run_model_resolver(for_model_resolver)

	if not ignore_vanilla:
		download_vanilla_textures(path, collect_used_vanilla_items(), cache_assets)

	if not ignore_painting:
		copy_painting_textures(path, ns, cache_assets)


# Resolution for arbitrary item ids
def ensure_item_images(item_ids: Iterable[str], cache_assets: bool = True) -> dict[str, str]:
	""" Make sure a PNG exists for every given item id, generating or downloading what is missing.

	The three namespace kinds are batched: project items go through a single ``model_resolver`` run,
	``minecraft:`` items through a single multithreaded download, and any other namespace is expected
	to already be on disk, in ``iso_renders_path`` or else in ``textures_folder``.
	Only ``textures_folder`` survives ``stewbeet clean``, so it is where hand made images belong.

	Args:
		item_ids:     Item ids, namespaced or bare (bare means the project namespace).
		cache_assets: Reuse the PNGs that already exist instead of regenerating them.
	Returns:
		dict[str, str]: Mapping of fully qualified item id to PNG path, missing ones left out.
	"""
	ns: str = Mem.ctx.project_id
	path: str = iso_renders_path()
	qualified: list[str] = sorted({item if ":" in item else f"{ns}:{item}" for item in item_ids})

	# Project items: one model_resolver run for the whole batch
	own: list[str] = [item.split(":", 1)[1] for item in qualified if item.startswith(f"{ns}:")]
	if own:
		os.makedirs(f"{path}/{ns}", exist_ok=True)
		queue: dict[str, str | Item] = build_model_resolver_queue(path, ns, cache_assets, only=own)
		if queue:
			run_model_resolver(queue)

	# Vanilla items: one multithreaded download for the whole batch
	vanilla: set[str] = {item.split(":", 1)[1] for item in qualified if item.startswith("minecraft:")}
	if vanilla:
		os.makedirs(f"{path}/minecraft", exist_ok=True)
		download_vanilla_textures(path, vanilla, cache_assets)

	return {item: image for item in qualified if (image := image_on_disk(item, ns)) is not None}


def image_on_disk(item: str, ns: str) -> str | None:
	""" Where the PNG of a qualified item id is, in the renders cache or else, for another pack's item, among the project textures.

	Warns, naming every place looked at, when it is in none of them.
	"""
	namespace, name = item.split(":", 1)
	textures_folder: str = Mem.ctx.meta.get("stewbeet", {}).get("textures_folder", "")
	candidates: list[str] = [item_image_path(item)]
	if textures_folder and namespace not in (ns, "minecraft"):
		candidates.append(f"{stp.clean_path(textures_folder)}/{namespace}/{name}.png")
	image_path: str | None = next((candidate for candidate in candidates if os.path.exists(candidate)), None)
	if image_path is None:
		expected: str = "' or '".join(stp.relative_path(candidate) for candidate in candidates)
		stp.warning(f"No image found for '{item}', expected it at '{expected}'")
	return image_path


def resolve_item_image(item_id: str, cache_assets: bool = True) -> str | None:
	""" Path of the PNG for a single item id, generating or downloading it when needed.

	Args:
		item_id:      Item id, namespaced or bare (bare means the project namespace).
		cache_assets: Reuse the PNG if it already exists instead of regenerating it.
	Returns:
		str | None: Path to the PNG, or None when it could not be resolved.
	"""
	qualified: str = item_id if ":" in item_id else f"{Mem.ctx.project_id}:{item_id}"
	return ensure_item_images([qualified], cache_assets).get(qualified)

