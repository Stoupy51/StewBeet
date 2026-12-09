
#> _your_namespace:custom_blocks/fluid_tank/destroy
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/_groups/minecraft_glass
#

# FluidCrafting
function fluid:v1/api/break_tank


# Replace the item with the custom one
execute as @n[type=item, nbt={Item: {id: "minecraft:glass"}}, distance=..1] run function _your_namespace:custom_blocks/fluid_tank/replace_item

# Decrease count scores
scoreboard players remove #total_custom_blocks _your_namespace.data 1
scoreboard players remove #total_vanilla_glass _your_namespace.data 1
scoreboard players remove #total_fluid_tank _your_namespace.data 1

# Kill the custom block entity
kill @s

