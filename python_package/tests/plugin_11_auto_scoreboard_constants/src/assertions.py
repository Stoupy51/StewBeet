
# Assertions for: stewbeet.plugins.auto.scoreboard_constants

# Imports
from beet import Context


# Main entry point
def beet_default(ctx: Context):
	ns: str = ctx.project_id
	ver: str = ctx.project_version

	# The plugin sets the constants in load/secondary, right after the objective is created
	secondary_path: str = f"{ns}:v{ver}/load/secondary"
	assert secondary_path in ctx.data.functions, \
		f"secondary load function must exist (required by scoreboard_constants): {secondary_path}"
	content: str = ctx.data.functions[secondary_path].text
	objective: str = f"scoreboard objectives add {ns}.data dummy"
	assert objective in content, "secondary must create the data objective"
	after_objective: str = content.split(objective, 1)[1]

	# All three constants used in the compute function must be initialised after the objective exists
	for constant in (0, 42, 100):
		assert f"scoreboard players set #{constant} {ns}.data {constant}" in after_objective, \
			f"secondary must initialise constant #{constant} after creating the objective"

	# The plugin collects the constants in a set, so each one is set once
	assert content.count("scoreboard players set #42") == 1, \
		"constant #42 must appear exactly once in secondary"

