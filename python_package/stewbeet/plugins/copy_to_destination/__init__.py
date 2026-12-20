""" 📤 Copies the built datapack, libraries and resource pack to every configured destination. """
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import contextlib
import functools
import hashlib
import os
import posixpath
import shutil
from collections import Counter
from dataclasses import dataclass, field

import stouputils as stp
from beet import Context

from ...core.utils.libs import lib_archives
from ...dependencies.download_manager import get_lib_paths
from .sftp import SftpPool, is_sftp_path, remote_path_of

# Constants
CACHE_NAME: str = "stewbeet_copy_destinations"
""" Beet cache slot holding the sha1 of every file already sent to each remote destination. """
MAX_COPY_WORKERS: int = 8
""" Upper bound on concurrent copies: SFTP puts are latency bound, local copies are disk bound. """


# Classes
@dataclass(frozen=True)
class CopyTask:
	""" A single file to place at a single destination. """
	src: str
	""" Absolute or relative path of the local file to copy. """
	dst: str
	""" Destination, either a local path or an ``sftp://user@host/path`` URL. """
	group: str
	""" Label used to group destinations in the summary log. """

# The copy pass counts remote cache hits and records which groups were copied.
@dataclass
class CopyReport:
	""" Outcome of a batch of copy tasks. """
	copied: set[str] = field(default_factory=set[str])
	""" Groups for which at least one file was actually written. """
	skipped: int = 0
	""" Number of remote files left untouched because they were already up to date. """


# Main entry point
@stp.measure_time(message="Execution time of 'stewbeet.plugins.copy_to_destination'")
@stp.handle_error(message="Error during 'stewbeet.plugins.copy_to_destination'")
def beet_default(ctx: Context) -> None:
	""" Copy destination plugin for StewBeet.
	Copies the datapack (not merged) and all libs zips to all datapack destinations.
	Copies the resource pack (merged if available, otherwise normal) to all resource pack destinations.

	Args:
		ctx: The beet context.
	"""
	# Assertions
	assert ctx.output_directory, "Output directory must be specified in the project configuration."
	assert ctx.project_name, "Project name must be specified in the project configuration."

	# Get configuration data from context
	stewbeet_config = ctx.meta.get("stewbeet", {})
	build_copy_destinations = stewbeet_config.get("build_copy_destinations", {})

	if not build_copy_destinations:
		return

	datapack_destinations: list[str] = build_copy_destinations.get("datapack", [])
	resource_pack_destinations: list[str] = build_copy_destinations.get("resource_pack", [])

	if not datapack_destinations and not resource_pack_destinations:
		return
	project_name_simple = ctx.project_name.replace(" ", "")
	output_path: str = str(ctx.output_directory)

	# Gather every copy up front so they can all run concurrently
	tasks: list[CopyTask] = []
	if datapack_destinations:
		tasks += _datapack_tasks(ctx, output_path, project_name_simple, datapack_destinations)
		tasks += _official_lib_tasks(ctx, datapack_destinations)
	if resource_pack_destinations:
		tasks += _resource_pack_tasks(output_path, project_name_simple, resource_pack_destinations)

	report: CopyReport = _run_copy_tasks(ctx, tasks)

	# Summarize per group, using the destination list the group was built from
	groups: dict[str, list[str]] = {
		"datapacks": datapack_destinations,
		"official libraries": datapack_destinations,
		"resource pack": resource_pack_destinations,
	}
	for group, destinations in groups.items():
		if group in report.copied:
			stp.info(f"Copied {group} to destinations: {', '.join(stp.relative_path(x) for x in destinations)}")
	if report.skipped:
		stp.debug(f"Skipped {report.skipped} remote file(s) already up to date")


def _datapack_tasks(ctx: Context, output_path: str, project_name_simple: str, destinations: list[str]) -> list[CopyTask]:
	""" Build the copy tasks for the main datapack and every library datapack.

	Args:
		output_path:         The output directory path.
		project_name_simple: The simplified project name.
		destinations:        List of destination paths for datapacks.
	Returns:
		list[CopyTask]: One task per (file, destination) pair.
	"""
	tasks: list[CopyTask] = []
	main_datapack: str = f"{output_path}/{project_name_simple}_datapack.zip"

	if os.path.exists(main_datapack):
		tasks.extend(CopyTask(main_datapack, f"{dest}/{os.path.basename(main_datapack)}", "datapacks") for dest in destinations)

	# Copy all library datapacks
	for lib_zip in lib_archives(ctx, "datapack"):
		tasks.extend(CopyTask(lib_zip, f"{dest}/{os.path.basename(lib_zip)}", "datapacks") for dest in destinations)
	return tasks


def _resource_pack_tasks(output_path: str, project_name_simple: str, destinations: list[str]) -> list[CopyTask]:
	""" Build the copy tasks for the resource pack, preferring the merged one when it exists.

	Args:
		output_path:         The output directory path.
		project_name_simple: The simplified project name.
		destinations:        List of destination paths for resource packs.
	Returns:
		list[CopyTask]: One task per destination.
	"""
	merged_resource_pack: str = f"{output_path}/{project_name_simple}_resource_pack_with_libs.zip"
	normal_resource_pack: str = f"{output_path}/{project_name_simple}_resource_pack.zip"
	is_merged: bool = os.path.exists(merged_resource_pack)
	resource_pack_to_copy: str = merged_resource_pack if is_merged else normal_resource_pack

	if not os.path.exists(resource_pack_to_copy):
		return []

	# Keep the "_with_libs" suffix in the destination name only when the merged pack is used
	dest_name: str = f"{project_name_simple}_resource_pack{'_with_libs' if is_merged else ''}.zip"
	return [CopyTask(resource_pack_to_copy, f"{dest}/{dest_name}", "resource pack") for dest in destinations]


def _official_lib_tasks(ctx: Context, datapack_destinations: list[str]) -> list[CopyTask]:
	""" Build the copy tasks for every downloaded official library.

	Args:
		ctx:                   The beet context (used to resolve download paths).
		datapack_destinations: List of destination paths for datapacks.
	Returns:
		list[CopyTask]: One task per (library, destination) pair.
	"""
	tasks: list[CopyTask] = []
	for dl in get_lib_paths(ctx):
		if not dl.datapack_path or not os.path.exists(dl.datapack_path):
			continue
		tasks.extend(CopyTask(dl.datapack_path, f"{dest}/{dl.name}.zip", "official libraries") for dest in datapack_destinations)
	return tasks


def _file_sha1(path: str) -> str:
	""" Hash a file with sha1, reading it in chunks.

	Args:
		path: Path of the file to hash.
	Returns:
		str: Hexadecimal digest.
	"""
	digest = hashlib.sha1()
	with open(path, "rb") as f:
		while chunk := f.read(1 << 20):
			digest.update(chunk)
	return digest.hexdigest()


def _deduplicate_tasks(tasks: list[CopyTask]) -> list[CopyTask]:
	""" Drop tasks that would write the same file twice.

	Local destinations are compared after resolving symlinks, so two configured folders pointing
	at the same directory (a common Minecraft ``resourcepacks`` setup) are copied to only once,
	instead of racing each other on the same file.

	Args:
		tasks: The tasks to filter.
	Returns:
		list[CopyTask]: The tasks with duplicate destinations removed, order preserved.
	"""
	unique: list[CopyTask] = []
	seen: set[str] = set()
	for task in tasks:
		key: str = task.dst if is_sftp_path(task.dst) else os.path.normcase(os.path.realpath(task.dst))
		if key not in seen:
			seen.add(key)
			unique.append(task)
	return unique


def _run_copy_tasks(ctx: Context, tasks: list[CopyTask]) -> CopyReport:
	""" Run every copy task, in parallel, skipping remote files that are already up to date.

	Remote destinations are the expensive ones: most of what gets uploaded (music libraries,
	bookshelf modules, ...) is byte-identical from one build to the next. The sha1 of what was
	last sent to each destination is kept in the beet cache and compared against the local file,
	so only genuinely changed files travel over the network.

	Args:
		ctx:   The beet context, used for the upload cache.
		tasks: The copy tasks to execute.
	Returns:
		CopyReport: Which groups wrote something, and how many uploads were skipped.
	"""
	# Drop duplicates: two configured destinations can be the same folder through a symlink
	tasks = _deduplicate_tasks(tasks)
	report: CopyReport = CopyReport()
	if not tasks:
		return report

	cache = ctx.cache[CACHE_NAME]
	uploaded: dict[str, str] = cache.json.setdefault("uploaded", {})

	# Hash each distinct source once, only when a remote destination needs it
	remote_tasks: list[CopyTask] = [task for task in tasks if is_sftp_path(task.dst)]
	hashes: dict[str, str] = {src: _file_sha1(src) for src in {t.src for t in remote_tasks} if os.path.exists(src)}

	missing_dirs, remote_sizes = _list_remote_dirs({t.dst for t in remote_tasks})

	def is_up_to_date(task: CopyTask) -> bool:
		""" True when the exact same bytes are already sitting at this destination. """
		return (
			uploaded.get(task.dst) == hashes.get(task.src, "")
			and remote_sizes.get(remote_path_of(task.dst)) == os.path.getsize(task.src)
		)

	pending_remote: list[CopyTask] = [t for t in remote_tasks if not is_up_to_date(t)]
	report.skipped = len(remote_tasks) - len(pending_remote)

	local_tasks: list[CopyTask] = [t for t in tasks if not is_sftp_path(t.dst)]
	missing_local_dirs = Counter(d for t in local_tasks if not os.path.exists(d := os.path.dirname(t.dst)))
	for directory, count in missing_local_dirs.items():
		stp.warning(f"Destination directory '{directory}' does not exist. Skipped {count} file(s).")

	runnable: list[CopyTask] = [t for t in local_tasks if os.path.dirname(t.dst) not in missing_local_dirs] + pending_remote
	if not runnable:
		return report

	run_task = functools.partial(_run_task, missing_dirs=missing_dirs, hashes=hashes, uploaded=uploaded)
	results: list[tuple[str, bool]] = stp.multithreading(run_task, runnable, max_workers=min(MAX_COPY_WORKERS, len(runnable)))
	report.copied = {group for group, copied in results if copied}

	cache.json["uploaded"] = uploaded
	return report


def _run_task(task: CopyTask, missing_dirs: set[str], hashes: dict[str, str], uploaded: dict[str, str]) -> tuple[str, bool]:
	""" Copy one file, locally or over SFTP, recording the sha1 of what was uploaded.

	Args:
		missing_dirs: Remote directories that do not exist, where nothing is uploaded.
		hashes:       Sha1 of each local source a remote destination needs.
		uploaded:     Sha1 last sent to each remote destination, updated.
	Returns:
		The task's group, and whether the file was copied.
	"""
	if not is_sftp_path(task.dst):
		return task.group, _copy_local(task.src, task.dst)
	if posixpath.dirname(remote_path_of(task.dst)) in missing_dirs:
		return task.group, False
	SftpPool.put(task.dst, task.src)
	if task.src in hashes:
		uploaded[task.dst] = hashes[task.src]
	return task.group, True


def _list_remote_dirs(destinations: set[str]) -> tuple[set[str], dict[str, int]]:
	""" List the remote directories once, before any thread starts, in a single round trip per directory.

	It keeps the sha1 cache honest: a file deleted or truncated server-side is uploaded again instead of considered up to date.

	Returns:
		The directories that do not exist, and the size of every file in the others by remote path.
	"""
	missing_dirs: set[str] = set()
	listed_dirs: set[str] = set()
	remote_sizes: dict[str, int] = {}
	for dst in destinations:
		remote_dir: str = posixpath.dirname(remote_path_of(dst))
		if remote_dir in listed_dirs or remote_dir in missing_dirs:
			continue
		sizes: dict[str, int] | None = SftpPool.list_sizes(dst)
		if sizes is None:
			stp.warning(f"Remote directory '{remote_dir}' does not exist. Cannot copy to '{dst}'.")
			missing_dirs.add(remote_dir)
			continue
		listed_dirs.add(remote_dir)
		remote_sizes.update(sizes)
	return missing_dirs, remote_sizes


def _copy_local(src: str, dst: str, max_retries: int = 10, delay: float = 1.0) -> bool:
	""" Copy a file on the local filesystem, retrying through the transient locks Minecraft holds.

	Args:
		src:         Source file path.
		dst:         Destination file path.
		max_retries: Maximum number of retry attempts.
		delay:       Delay in seconds between retries.
	Returns:
		bool: True if the file was copied.
	"""
	# Delete the destination file if it exists (optional, best effort)
	with contextlib.suppress(OSError):
		os.remove(dst)

	stp.retry(shutil.copy, exceptions=PermissionError, max_attempts=max_retries, delay=delay)(src, dst)
	return True

