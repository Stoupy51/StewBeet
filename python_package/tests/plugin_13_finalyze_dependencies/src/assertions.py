
# Assertions for: stewbeet.plugins.finalyze.dependencies

# Imports
from collections.abc import Iterator
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from typing import override

from beet import Cache, Context


# Main entry point
def beet_default(ctx: Context):
	ns: str = ctx.project_id

	# Lantern Load: minecraft:load tag
	assert "minecraft:load" in ctx.data.function_tags, \
		"minecraft:load function tag must be set up by dependencies"
	mc_load_text: str = ctx.data.function_tags["minecraft:load"].text
	assert "#load:_private/load" in mc_load_text, \
		"minecraft:load must reference #load:_private/load"

	# Lantern Load: load:_private/init function
	assert "load:_private/init" in ctx.data.functions, \
		"load:_private/init function must be created"
	init_content: str = ctx.data.functions["load:_private/init"].text
	assert "load.status" in init_content, \
		"load:_private/init must set up the load.status objective"

	# Lantern Load: load:_private/load tag
	assert "load:_private/load" in ctx.data.function_tags, \
		"load:_private/load tag must be created"
	private_load_text: str = ctx.data.function_tags["load:_private/load"].text
	assert "#load:_private/init" in private_load_text, \
		"load:_private/load must include the init tag"
	assert "#load:load" in private_load_text, \
		"load:_private/load must include the load phase"

	# Lantern Load: load:load tag references this pack
	assert "load:load" in ctx.data.function_tags, \
		"load:load tag must be created"
	load_load_text: str = ctx.data.function_tags["load:load"].text
	assert f"#{ns}:load" in load_load_text, \
		f"load:load must reference #{ns}:load for this pack"

	# Pack-specific load tag
	assert f"{ns}:load" in ctx.data.function_tags, \
		f"{ns}:load tag must be created"
	ns_load_text: str = ctx.data.function_tags[f"{ns}:load"].text
	assert f"#{ns}:enumerate" in ns_load_text, \
		f"{ns}:load must reference #{ns}:enumerate"
	assert f"#{ns}:resolve" in ns_load_text, \
		f"{ns}:load must reference #{ns}:resolve"

	# Lantern Load: load:_private/init tag
	assert "load:_private/init" in ctx.data.function_tags, \
		"load:_private/init tag must be created"

	# Library unpacked for Glare
	fluid = ctx.cache["stewbeet_libs"].directory / "fluid"
	assert (fluid / "data/fluid/function/enumerate.mcfunction").exists(), \
		"the library must be unpacked in the folder glare.toml names"
	assert "81" not in (fluid / "pack.mcmeta").read_text(encoding="utf-8"), \
		"the library must take the pack formats of the project, or Glare leaves it out"

	# Any download of beet's caches outlives a busy server
	with TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), BusyOnceHandler) as server:
		Thread(target=server.serve_forever, daemon=True).start()
		downloaded: Path = Cache(Path(tmp, "cache")).download(f"http://127.0.0.1:{server.server_port}/data.json")
		server.shutdown()
		assert downloaded.read_bytes() == b"content", \
			"a download answered by a 503 must be tried again"


class BusyOnceHandler(SimpleHTTPRequestHandler):
	""" Answers 503 to the first request, then the content. """
	statuses: Iterator[int] = iter((503, 200))

	@override
	def do_GET(self) -> None:
		self.send_response(next(self.statuses))
		self.end_headers()
		self.wfile.write(b"content")

