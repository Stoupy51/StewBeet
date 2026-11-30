
# Lazy imports (PEP 810), ignored before Python 3.15
from stouputils.lazy import ALWAYS_LAZY

__lazy_modules__ = ALWAYS_LAZY

# Imports
import os
from string import ascii_lowercase, digits

import stouputils as stp
from beet import JukeboxSong, Sound
from mutagen.oggvorbis import OggVorbis
from stouputils.typing import JsonDict

from ..__memory__ import Mem
from ..cls.items.item import Item
from ..utils.sounds import add_sound


# Cleaning function
def clean_record_name(name: str) -> str:
	""" Clean a record name by removing special characters and converting to lowercase.

	Args:
		name: The name to clean

	Returns:
		str: The cleaned name containing only lowercase letters, numbers and underscores
	"""
	name = name.replace(".ogg", "").lower()
	to_replace = [" ", "-", "__"]
	name = "".join([c for c in name if c in [*ascii_lowercase, *digits, *to_replace]])
	for r in to_replace:
		while r in name:
			name = name.replace(r, "_")
	return name


# Custom records
@stp.handle_error(error_log=stp.LogLevels.WARNING)
def generate_custom_records(
	records: dict[str, str] | str | None = "auto",
	category: str | None = None,
	attenuation_distance: int | None = None,
) -> None:
	""" Generate custom records from the files in assets/records/, copying them to the definitions and the resource pack.

	Args:
		records:              The custom records to apply.
			Ex: {"record_1": "My first Record.ogg", "record_2": "A second one.ogg"}
		category:             The definitions category to apply to the custom records (ex: "music").
		attenuation_distance: Blocks after which the record stops being heard, None for the vanilla 16.
	"""
	# Assertions
	assert records is None or isinstance(records, dict) or records in ["auto", "all"], (
		f"Error during custom record generation: records must be a dictionary, 'auto', or 'all' (got {type(records).__name__})"
	)
	records_folder: str = stp.clean_path(Mem.ctx.meta.get("stewbeet", {}).get("records_folder", ""))
	assert records_folder != "", \
		"Records folder path not found in 'ctx.meta.stewbeet.records_folder'. Please set a directory path in project configuration."

	for record, sound in records_to_generate(records, records_folder).items():
		# Validate sound file format
		if not isinstance(sound, str):  # pyright: ignore[reportUnnecessaryIsInstance]
			stp.error(f"Error during custom record generation: sound '{sound}' is not a string, got {type(sound).__name__}")
		if not sound.endswith(".ogg"):
			stp.warning(f"Error during custom record generation: sound '{sound}' is not an ogg file")
			continue

		# Extract item name from sound file
		item_name: str = os.path.splitext(sound)[0] # Remove the file extension

		# Create definitions entry for the record
		obj = Item(
			id=record,
			manual_category=category,
			components={
				"custom_data": {
					Mem.ctx.project_id:{record: True},
					"smithed":{"dict":{"record": {record: True, "item_name": item_name}}},
				},
				"item_name": {"text":"Music Disc", "italic": False},
				"jukebox_playable": f"{Mem.ctx.project_id}:{record}",
				"max_stack_size": 1,
				"rarity": "rare",
			}
		)

		file_path: str = f"{records_folder}/{sound}"
		if os.path.exists(file_path):
			register_record_song(obj, record, item_name, file_path, attenuation_distance)
		else:
			stp.warning(f"Error during custom record generation: path '{file_path}' does not exist")


def records_to_generate(records: dict[str, str] | str | None, records_folder: str) -> dict[str, str]:
	""" Record id to sound file: the given mapping, or every sound of the records folder for None, "auto" or "all".

	A project without a records folder, a datapack alone for instance, has no records.
	"""
	if records and records not in ("auto", "all"):
		return records  # pyright: ignore[reportReturnType]
	if not os.path.isdir(records_folder):
		return {}
	songs: list[str] = [x for x in sorted(os.listdir(records_folder)) if x.endswith((".ogg",".wav"))]
	return {clean_record_name(file): file for file in songs}


def register_record_song(obj: Item, record: str, item_name: str, file_path: str, attenuation_distance: int | None) -> None:
	""" Write the jukebox song and the streamed sound of one record, its length read off the Ogg file. """
	try:
		duration: int = round(OggVorbis(file_path).info.length)  # pyright: ignore[reportAttributeAccessIssue, reportUnknownArgumentType, reportUnknownMemberType]
		json_song: JsonDict = {
			"comparator_output": duration % 16,
			"length_in_seconds": duration + 1,
			"sound_event": {"sound_id":f"{Mem.ctx.project_id}:{record}"},
			"description": {"text": item_name}
		}
		Mem.ctx.data[f"{Mem.ctx.project_id}:{record}"] = JukeboxSong(stp.json_dump(json_song))
		obj.components["custom_data"]["smithed"]["dict"]["jukebox_song"] = json_song
		add_sound(Mem.ctx, sounds=Sound(source_path=file_path, stream=True, attenuation_distance=attenuation_distance), name=record)
	except Exception as e:
		stp.error(f"Error during custom record generation of '{file_path}', make sure it is using proper Ogg format: {e}")

